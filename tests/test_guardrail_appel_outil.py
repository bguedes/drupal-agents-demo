"""Garde-fou « appel_outil_repare » : un appel d'outil que le modèle écrit dans le texte de sa réponse est converti
en vrai appel et exécuté.

Constaté avec Qwen2.5 14B en 4 bits, à l'identique à chaque essai (temperature=0) : sur « Le tarif de la carte
résident est-il cohérent sur le site ? », la réponse finale affichée était le JSON brut de l'appel, précédé de
caractères parasites à la place du marqueur <tool_call>.
"""
import pytest
from langchain_core.messages import AIMessage, ToolMessage

from server.agents import graph as G
from server.agents import guardrails as R
from server.api import chat_stream

TOOLS = {"compare_sources", "list_stale_content", "audit_page", "query_content"}
OBSERVED = ('علينе\n{"name": "compare_sources", "arguments": {"topic": "tarif de la carte résident"}}\n'
            "</tool_call>")


@pytest.mark.parametrize("text, expected", [
    (OBSERVED, ("compare_sources", {"topic": "tarif de la carte résident"})),
    ('<tool_call>\n{"name": "list_stale_content", "arguments": {}}\n</tool_call>', ("list_stale_content", {})),
    ('{"name": "audit_page", "arguments": "{\\"page\\": \\"PACS\\"}"}', ("audit_page", {"page": "PACS"})),
    ('Je vérifie. {"name": "query_content", "args": {"service": "education"}}',
     ("query_content", {"service": "education"})),
])
def test_text_tool_call_is_recognised(text, expected):
    call = R.text_tool_call(text, TOOLS)
    assert (call["name"], call["args"]) == expected


@pytest.mark.parametrize("text", [
    "Les tarifs sont cohérents.",
    '{"name": "create_request", "arguments": {}}',  # outil d'un autre agent : pas réparé
    '{"name": "compare_sources", "arguments": "pas du json"}',
    'Exemple de données : {"nom": "Dupont"}',
])
def test_ordinary_text_is_left_alone(text):
    assert R.text_tool_call(text, TOOLS) is None
    msg = AIMessage(text)
    assert R.repair_text_tool_call(msg, TOOLS) is msg


class WritesToolCallAsTextLLM:
    """Copilote éditorial simulé : écrit l'appel en texte (comme Qwen), puis répond avec ce qu'il a lu."""

    def bind(self, **_):
        return self

    def bind_tools(self, _tools, **_):
        return self

    def invoke(self, messages):
        last = messages[-1]
        if isinstance(last, ToolMessage):
            return AIMessage("Lu : " + last.content[:300])
        return AIMessage(OBSERVED)


def test_text_tool_call_is_executed_and_traced(monkeypatch):
    monkeypatch.setattr(G, "llm", lambda: WritesToolCallAsTextLLM())
    seen = []
    result = G.run_turn_traced(G.build_graph(), "Le tarif de la carte résident est-il cohérent sur le site ?",
                               "editorial", "repare", on_event=lambda n, i: seen.append(i))
    assert any(isinstance(m, ToolMessage) and m.name == "compare_sources" for m in seen)  # l'outil a tourné
    assert result.answer.startswith("Lu : ") and "tool_call" not in result.answer
    events = [e for m in seen for name, e in chat_stream.step_events("agent_editorial", m) if name == "guardrail"]
    assert events[0].name == "appel_outil_repare"
