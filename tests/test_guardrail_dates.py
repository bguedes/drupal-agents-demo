"""Garde-fou « donnee_non_sourcee » : les dates d'une réponse du copilote éditorial qu'aucune source du tour ne
contient sont signalées, sans modifier le texte proposé.

Constaté avec Qwen2.5 14B sur « Audite la page Inscriptions scolaires et propose une version à jour en langage
clair » : il a décalé les années (« rentrée 2026-2027, du 1er février au 31 mars 2026 ») au lieu de laisser les
dates à compléter, et la période proposée était déjà passée (nous étions le 20 décembre 2026).
"""
from datetime import date

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from server.agents import graph as G
from server.agents import guardrails as R
from server.api import chat_stream
from server.core.fr_dates import cited_dates

QUESTION = "Audite la page Inscriptions scolaires et propose une version à jour en langage clair"
AUDIT = ("AUDIT de « Inscriptions scolaires »\n- Dernière mise à jour : 2023-02-01\n\nTEXTE DE LA PAGE :\n"
         "Les inscriptions pour la rentrée scolaire 2023-2024 sont ouvertes du 1er février au 31 mars 2023.")
TURN = [HumanMessage(QUESTION), ToolMessage(AUDIT, tool_call_id="a1", name="audit_page")]
OBSERVED = ("Les inscriptions scolaires sont ouvertes. Pour la rentrée 2026-2027, les familles peuvent s'inscrire "
            "du 1er février au 31 mars 2026.")


@pytest.mark.parametrize("text, expected", [
    ("du 1er février au 31 mars 2026", {date(2026, 2, 1), date(2026, 3, 31)}),
    ("le 5 Janvier 2026 et le 14 juillet", {date(2026, 1, 5)}),  # sans année ni date qui suit : ignorée
    ("le 14 juillet, puis le 3 mars 2027", {date(2027, 3, 3)}),  # trop loin pour prendre l'année suivante
    ("le 31 février 2026", set()),
])
def test_cited_dates(text, expected):
    assert cited_dates(text) == expected


@pytest.mark.parametrize("answer, expected", [
    (OBSERVED, ["1er février 2026", "31 mars 2026", "2027"]),
    # 2026 seule est l'année en cours (date du jour, connue du modèle) : elle n'est pas signalée
    ("La page date de 2023 : les inscriptions du 1er février au 31 mars 2023 sont closes.", []),
    ("Inscriptions : [à compléter par le service Éducation : dates 2027-2028].", []),
    ("Le tarif change le 1er janvier 2027.", ["1er janvier 2027"]),
    ("Aucune date dans cette réponse.", []),
])
def test_unsourced_dates(monkeypatch, answer, expected):
    monkeypatch.setattr(R, "TODAY_FR", "20/12/2026")
    assert R.unsourced_dates(answer, TURN) == expected


def test_iso_date_of_a_tool_result_is_a_source():
    """Constaté avec Gemma 4 : « modifié le 2025-12-10 », cité « 10 décembre 2025 », était signalé sans source."""
    turn = [HumanMessage("Compare les tarifs de la cantine."),
            ToolMessage("Nouveaux tarifs (Actualité, modifié le 2025-12-10)", tool_call_id="c1")]
    assert R.unsourced_dates("L'actualité du 10 décembre 2025 annonce une nouvelle grille.", turn) == []
    assert R.unsourced_dates("L'actualité du 11 décembre 2025.", turn) == ["11 décembre 2025"]


def test_tool_call_is_not_checked():
    msg = AIMessage("", tool_calls=[{"name": "audit_page", "id": "a1", "args": {"page": "PACS"}}])
    assert R.flag_unsourced_dates(msg, TURN) is msg


class InventsDatesLLM:
    """Copilote éditorial simulé : audite la page, puis propose des dates décalées (comme Qwen)."""

    def bind(self, **_):
        return self

    def bind_tools(self, _tools, **_):
        return self

    def invoke(self, messages):
        if isinstance(messages[-1], ToolMessage):
            return AIMessage(OBSERVED)
        return AIMessage("", tool_calls=[{"name": "audit_page", "id": "a1",
                                          "args": {"page": "Inscriptions scolaires"}}])


def test_unsourced_dates_are_flagged_in_answer_and_trace(monkeypatch):
    monkeypatch.setattr(R, "TODAY_FR", "20/12/2026")
    monkeypatch.setattr(G, "llm", lambda: InventsDatesLLM())
    seen = []
    result = G.run_turn_traced(G.build_graph(), QUESTION, "editorial", "dates", on_event=lambda n, i: seen.append(i))
    assert result.answer.startswith(OBSERVED)  # le texte proposé n'est pas modifié
    assert "⚠️ À vérifier avant publication" in result.answer and "1er février 2026" in result.answer
    events = [e for m in seen for name, e in chat_stream.step_events("agent_editorial", m) if name == "guardrail"]
    assert events[-1].name == "donnee_non_sourcee"
    assert events[-1].details == ["1er février 2026", "31 mars 2026", "2027"]


class CitizenDateLLM:
    """Agent Info simulé : cherche dans le site, puis répond avec une date absente des résultats."""

    def bind(self, **_):
        return self

    def bind_tools(self, _tools, **_):
        return self

    def invoke(self, messages):
        if messages[0].content.startswith("Tu es le routeur"):
            return AIMessage('{"route": "info"}')
        if isinstance(messages[-1], ToolMessage):
            return AIMessage("Le prochain conseil municipal a lieu le 3 mars 2031.")
        return AIMessage("", tool_calls=[{"name": "search_site", "id": "s1", "args": {"query": "conseil municipal"}}])


def test_citizen_answers_are_not_checked(monkeypatch):
    """Le garde-fou ne vaut que pour le copilote : une réponse aux usagers ne reçoit pas d'avertissement interne."""
    monkeypatch.setattr(G, "llm", lambda: CitizenDateLLM())
    answer = G.run_turn(G.build_graph(), "Quand a lieu le conseil municipal ?", "citoyen", "citoyen-dates")
    assert answer == "Le prochain conseil municipal a lieu le 3 mars 2031."


def test_editorial_prompt_forbids_invented_data():
    assert "N'invente jamais une date" in G.EDITORIAL_PROMPT and "[à compléter" in G.EDITORIAL_PROMPT
    assert "vouvoiement" in G.EDITORIAL_PROMPT and "étapes numérotées" in G.EDITORIAL_PROMPT
