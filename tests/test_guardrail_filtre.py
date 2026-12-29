"""Garde-fou « filtre_non_demande » : un filtre de search_site que la question ne justifie pas est retiré.

Constaté avec Qwen2.5 14B : sur « Combien coûte la cantine avec un quotient familial de 800 euros ? », le modèle
ajoute content_type="page" ; l'actualité des tarifs 2026 n'est jamais lue et la réponse donne les tarifs 2024.
"""
import pytest
from langchain_core.messages import AIMessage, ToolMessage

from server.agents import graph as G
from server.agents import guardrails as R
from server.api import chat_stream

QUESTION = "Combien coûte la cantine avec un quotient familial de 800 euros ?"


@pytest.mark.parametrize("args, question, dropped", [
    ({"query": "cantine", "content_type": "page"}, QUESTION, ["content_type"]),
    ({"query": "cantine", "content_type": "Actualités"}, "Quelles sont les dernières actualités sur la cantine ?", []),
    ({"query": "concert", "content_type": "evenement"}, "Y a-t-il un concert ce week-end ?", []),
    ({"query": "piscine", "content_type": "faq"}, "La piscine est-elle ouverte ?", ["content_type"]),
    ({"query": "cantine", "content_type": "all"}, QUESTION, []),
    ({"query": "cantine", "service": "Éducation"}, QUESTION, ["service"]),
    ({"query": "inscription", "service": "Éducation"}, "Comment fonctionne l'éducation à Valmont ?", []),
    ({"query": "tarifs", "updated_after": "2026-01-01"}, QUESTION, ["updated_after"]),
    ({"query": "tarifs", "updated_after": "2026-01-01"}, "Quels tarifs ont changé depuis janvier ?", []),
    ({"query": "cantine", "content_type": "page", "service": "Éducation", "updated_after": "2025-01-01"}, QUESTION,
     ["content_type", "service", "updated_after"]),
])
def test_unrequested_filters(args, question, dropped):
    assert R.unrequested_filters(args, question) == dropped


def test_message_is_left_untouched_without_unrequested_filter():
    msg = AIMessage("", tool_calls=[{"name": "search_site", "id": "s1", "args": {"query": "cantine"}}])
    assert R.drop_unrequested_filters(msg, QUESTION) is msg


def test_other_tools_are_not_checked():
    msg = AIMessage("", tool_calls=[{"name": "query_content", "id": "q1", "args": {"content_type": "page"}}])
    assert R.drop_unrequested_filters(msg, QUESTION) is msg


class FiltersPagesLLM:
    """Agent Info simulé : cherche avec content_type="page" (comme Qwen), puis répond avec ce qu'il a lu."""

    def bind(self, **_):
        return self

    def bind_tools(self, _tools, **_):
        return self

    def invoke(self, messages):
        if messages[0].content.startswith("Tu es le routeur"):
            return AIMessage('{"route": "info"}')
        last = messages[-1]
        if isinstance(last, ToolMessage):
            return AIMessage("Lu : " + last.content[:4000])
        return AIMessage("", tool_calls=[{"name": "search_site", "id": "s1",
                                          "args": {"query": "tarifs de la cantine",
                                                   "content_type": "page"}}])


def test_unrequested_filter_is_removed_and_newer_news_is_read(monkeypatch):
    monkeypatch.setattr(G, "llm", lambda: FiltersPagesLLM())
    seen = []
    result = G.run_turn_traced(G.build_graph(), QUESTION, "citoyen", "filtre", on_event=lambda n, i: seen.append(i))
    calls = [c for m in seen if isinstance(m, AIMessage) for c in m.tool_calls]
    assert calls and "content_type" not in calls[0]["args"]  # l'appel exécuté n'a plus le filtre
    assert [g for m in seen for g in R.guardrails_of(m)][0] == R.GUARDRAIL_FILTER
    assert "[Actualité" in result.answer  # sans le filtre, la recherche ramène aussi les actualités
    events = [e for m in seen for name, e in chat_stream.step_events("agent_info", m) if name == "guardrail"]
    assert events[0].name == "filtre_non_demande" and events[0].details == ["content_type=page"]
