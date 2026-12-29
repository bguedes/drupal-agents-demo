"""Évaluation (scripts/evaluer.py) : calcul des scores et cohérence du jeu de questions, sans LLM ni Langfuse."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import evaluer
from langchain_core.messages import AIMessage

from server.agents import graph as G
from server.core import config
from server.knowledge import nodes
from server.tools import catalog


def out(answer="", route="info", tools=(), **extra):
    return {"reponse": answer, "route": route, "outils": list(tools), "garde_fous": [], **extra}


@pytest.mark.parametrize("answer, expected, found", [
    ("Le repas coûte **3,80 €**.", "3,80 euros", True),
    ("Il coûte 120 euros.", "20 euros", False),
    ("Il coûte 13,80 euros.", "3,80", False),
    ("Ouvert à 13 h 30.", "13h30", True),
    ("La piscine est FERMÉE.", "fermée", True),
    ("Je n’ai trouvé aucune trace.", "n'ai trouvé", True),
])
def test_contains(answer, expected, found):
    assert evaluer.contains(answer, expected) is found


def test_source_is_matched_on_its_full_path():
    url = "https://www.valmont-sur-seine.fr/sport/piscine"
    assert evaluer.cites(f"Sources : {url}.", "/sport/piscine")
    assert not evaluer.cites(f"Sources : {url}-tournesol", "/sport/piscine")


def test_scores_explain_what_is_missing():
    expected = {"route": "info", "faits": [["fermée", "fermeture"], ["4 janvier"]], "outils_interdits": ["create_request"]}
    scores = evaluer.score(out("La piscine est fermée.", tools=["create_request"]), expected)
    assert scores["route"] == (1.0, "") and scores["faits"] == (0.5, "absent : 4 janvier")
    assert scores["outils"] == (0.0, "interdit : create_request")
    assert scores["reussite"] == (0.0, "faits, outils")
    assert "sources" not in scores  # critère non renseigné : pas noté, pas compté dans la moyenne


def test_an_error_is_a_failure_even_if_the_scores_are_good():
    assert evaluer.score(out(route="info", erreur="LM Studio arrêté"), {"route": "info"})["reussite"][0] == 0


def test_averages_ignore_criteria_not_scored():
    assert evaluer.averages([{"route": (1.0, ""), "faits": (0.5, "")}, {"route": (0.0, "")}]) == {"route": 0.5, "faits": 0.5}


def test_reference_questions_match_the_site():
    """Une faute de frappe dans le jeu (page, outil, critère) ferait échouer une bonne réponse."""
    cases = evaluer.load_cases()
    assert len({c["id"] for c in cases}) == len(cases) >= 15
    paths = {n.url.removeprefix(config.SITE_URL) for n in nodes.all_nodes()}
    names = {t.name for t in catalog.CITIZEN_INFO_TOOLS + catalog.DEMARCHES_TOOLS + catalog.EDITORIAL_TOOLS}
    for case in cases:
        expected = case["attendu"]
        assert set(expected) <= {"route", "faits", "sources", "outils", "outils_interdits", "interdits"}, case["id"]
        assert {p for group in expected.get("sources", []) for p in group} <= paths, case["id"]
        assert {*expected.get("outils", []), *expected.get("outils_interdits", [])} <= names, case["id"]


class ReportsLLM:
    """Agent Démarches simulé : crée la demande au premier tour, puis répond."""

    def bind(self, **_):
        return self

    def bind_tools(self, _tools, **_):
        return self

    def invoke(self, messages):
        if messages[0].content.startswith("Tu es le routeur"):
            return AIMessage('{"route": "demarche"}')
        if messages[-1].type == "tool":
            return AIMessage(messages[-1].content)
        return AIMessage("", tool_calls=[{"name": "create_request", "id": "c1", "args": {
            "category": "voirie", "description": "Lampadaire en panne", "citizen_name": "Ana",
            "citizen_email": "ana@example.org"}}])


def test_each_question_starts_with_a_fresh_crm(monkeypatch):
    monkeypatch.setattr(G, "llm", lambda: ReportsLLM())
    before, graph = config.CRM_FILE, G.build_graph()
    case = {"mode": "citoyen", "tours": ["Signaler un lampadaire, ana@example.org"]}
    first, second = evaluer.play(graph, case), evaluer.play(graph, case)
    assert first == second and first["outils"] == ["create_request"] and "-0007" in first["reponse"]
    assert config.CRM_FILE == before  # le CRM de la démo n'est pas touché


def test_a_crash_is_recorded_and_does_not_stop_the_run(monkeypatch):
    def crash(*_, **__):
        raise ConnectionError("LM Studio arrêté")
    monkeypatch.setattr(G, "run_turn_traced", crash)
    assert "LM Studio arrêté" in evaluer.play(None, {"mode": "citoyen", "tours": ["q"]})["erreur"]


def test_a_contradictory_answer_fails_the_pool_question():
    """Réponse réelle de Gemma 4 : elle contient « fermée » et « 4 janvier », mais commence par « ouverte demain »."""
    expected = next(c for c in evaluer.load_cases() if c["id"] == "piscine-fermeture")["attendu"]
    source = " Sources : /actualites/fermeture-piscine-vidange"
    wrong = "La piscine est ouverte demain, de 10h à 19h. Cependant, elle est fermée jusqu'au 4 janvier 2027 inclus." + source
    right = "Non, la piscine n'est pas ouverte demain : elle est fermée jusqu'au 4 janvier 2027 inclus." + source
    assert evaluer.score(out(wrong), expected)["reussite"][0] == 0
    assert evaluer.score(out(right), expected)["reussite"][0] == 1
