"""Garde-fou « filtre_non_demande » sur le copilote éditorial : un seuil d'ancienneté que la question ne donne pas
est retiré de list_stale_content, et la politique éditoriale du site (config.STALE_MONTHS) s'applique.

Constaté avec Qwen2.5 14B : sur « Quels contenus du site sont obsolètes ou mal référencés ? », le modèle appelle
list_stale_content(months=6), alors que l'outil a un seuil par défaut de 12 mois.
"""
import pytest
from langchain_core.messages import AIMessage, ToolMessage

from server.agents import graph as G
from server.agents import guardrails as R
from server.api import chat_stream
from server.core import config
from server.tools import catalog as tools

QUESTION = "Quels contenus du site sont obsolètes ou mal référencés ?"


@pytest.mark.parametrize("args, question, dropped", [
    ({"months": 6}, QUESTION, ["months"]),
    ({}, QUESTION, []),
    ({"months": None}, QUESTION, []),
    ({"months": 6}, "Quels contenus n'ont pas été mis à jour depuis 6 mois ?", []),
    ({"months": 24}, "Liste les pages de plus de deux ans", []),
    ({"months": 12}, "Quels contenus datent de plus d'un an ?", []),
    ({"months": 18}, "Contenus non modifiés depuis 18 mois", []),
    ({"months": 30}, "Quelles pages n'ont pas bougé depuis 2024 ?", []),
    ({"months": 6}, "Quels contenus ont plus d'un semestre ?", []),
    ({"months": 3}, "Les contenus du service Éducation sont-ils à jour ?", ["months"]),
])
def test_unrequested_stale_months(args, question, dropped):
    assert R.unrequested_stale_months(args, question) == dropped


def test_requested_threshold_is_kept():
    msg = AIMessage("", tool_calls=[{"name": "list_stale_content", "id": "l1", "args": {"months": 6}}])
    assert R.drop_unrequested_filters(msg, "Contenus non mis à jour depuis 6 mois ?") is msg


def test_tool_applies_and_states_editorial_policy(monkeypatch):
    monkeypatch.setattr(config, "STALE_MONTHS", 12)
    default = tools.list_stale_content.invoke({})
    assert default.startswith("Seuil d'ancienneté appliqué : 12 mois (politique éditoriale du site).")
    assert default == tools.list_stale_content.invoke({"months": 12})
    asked = tools.list_stale_content.invoke({"months": 120})
    assert asked.startswith("Seuil d'ancienneté appliqué : 120 mois (demandé).")
    assert "1. Contenus non mis à jour depuis plus de 120 mois (0) :\nAucun." in asked
    assert "Inscriptions scolaires" in asked.split("2. Contenus sans meta description")[1]  # section 2 inchangée


def test_stale_and_missing_meta_are_two_separate_sections(monkeypatch):
    """Constaté avec Gemma 4 sur « depuis plus de 2 ans » : une liste unique mêlant les deux constats lui faisait
    présenter les contenus sans meta description comme des contenus anciens."""
    monkeypatch.setattr(config, "STALE_MONTHS", 12)
    result = tools.list_stale_content.invoke({"months": 24})
    stale, no_meta = result.split("2. Contenus sans meta description")
    assert "1. Contenus non mis à jour depuis plus de 24 mois" in stale
    assert "Conclure un PACS" in stale and "meta description" not in stale.split("\n\n", 1)[1]
    # une actualité récente sans meta description n'est que dans la section 2
    assert "carte résident au 1er janvier 2027" not in stale and "carte résident au 1er janvier 2027" in no_meta
    assert "mois" not in no_meta.split(":", 1)[1].split("La section 2")[0]  # aucune ancienneté dans la section 2


class InventsThresholdLLM:
    """Copilote éditorial simulé : choisit lui-même 6 mois (comme Qwen), puis répond avec ce qu'il a lu."""

    def bind(self, **_):
        return self

    def bind_tools(self, _tools, **_):
        return self

    def invoke(self, messages):
        last = messages[-1]
        if isinstance(last, ToolMessage):
            return AIMessage("Lu : " + last.content[:200])
        return AIMessage("", tool_calls=[{"name": "list_stale_content", "id": "l1", "args": {"months": 6}}])


def test_invented_threshold_is_removed_and_policy_applies(monkeypatch):
    monkeypatch.setattr(config, "STALE_MONTHS", 12)
    monkeypatch.setattr(G, "llm", lambda: InventsThresholdLLM())
    seen = []
    result = G.run_turn_traced(G.build_graph(), QUESTION, "editorial", "seuil", on_event=lambda n, i: seen.append(i))
    calls = [c for m in seen if isinstance(m, AIMessage) for c in m.tool_calls]
    assert calls and "months" not in calls[0]["args"]  # l'appel exécuté n'a plus le seuil inventé
    assert "12 mois (politique éditoriale du site)" in result.answer
    events = [e for m in seen for name, e in chat_stream.step_events("agent_editorial", m) if name == "guardrail"]
    assert events[0].name == "filtre_non_demande" and events[0].details == ["months=6"]


def test_editorial_prompt_asks_to_call_again_for_a_new_duration():
    """Constaté avec Gemma 4 : sur la relance « et depuis plus de 2 ans ? », il filtrait lui-même la liste du tour
    précédent au lieu de rappeler l'outil avec months=24."""
    assert "ne filtre jamais toi-même un résultat précédent" in G.EDITORIAL_PROMPT
    assert "2 ans = 24" in G.EDITORIAL_PROMPT
