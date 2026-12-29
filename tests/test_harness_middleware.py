"""Agents et middlewares (server/agents/harness.py) : l'agent Info est un sous-graphe create_agent (LLM simulé, sans réseau)."""
from langchain_core.messages import AIMessage, ToolMessage

from server.agents import graph as G


class RefusedThenFixedLLM:
    """Agent Info simulé : un premier appel refusé par le schéma (requête trop courte), puis un appel correct."""

    def bind(self, **_):
        return self

    def bind_tools(self, _tools, **_):
        return self

    def invoke(self, messages):
        if messages[0].content.startswith("Tu es le routeur"):
            return AIMessage('{"route": "info"}')
        last = messages[-1]
        if not isinstance(last, ToolMessage):
            return AIMessage("", tool_calls=[{"name": "search_site", "id": "bad", "args": {"query": "x"}}])
        if last.status == "error":
            return AIMessage("", tool_calls=[{"name": "search_site", "id": "ok", "args": {"query": "cantine"}}])
        return AIMessage("Réponse fondée sur le site.")


def _turn(graph, seen):
    return G.run_turn(graph, "Tarif de la cantine ?", "citoyen", "mw", on_event=lambda n, m: seen.append((n, m)))


def test_refused_arguments_are_explained_to_the_model(monkeypatch):
    monkeypatch.setattr(G, "llm", lambda: RefusedThenFixedLLM())
    seen = []
    assert _turn(G.build_graph(), seen) == "Réponse fondée sur le site."
    refused = next(m for n, m in seen if isinstance(m, ToolMessage) and m.status == "error")
    assert refused.content.startswith("Arguments refusés pour l'outil search_site")
    assert [n for n, _ in seen] == ["routeur", "agent_info", "outils_info", "agent_info", "outils_info",
                                    "agent_info"]


def test_second_turn_shows_only_its_own_steps(monkeypatch):
    """La sortie complète du sous-graphe (tout l'historique) n'est pas réémise comme des étapes du tour."""
    monkeypatch.setattr(G, "llm", lambda: RefusedThenFixedLLM())
    graph, first, second = G.build_graph(), [], []
    _turn(graph, first)
    _turn(graph, second)
    assert len(second) == len(first)
    state = graph.get_state({"configurable": {"thread_id": "citoyen-mw"}}).values["messages"]
    assert len(state) == 2 * len(first)  # par tour : la question, et un message par étape sauf la route
