"""Garde-fou « email_non_fourni » : une demande n'est jamais créée avec une adresse que l'usager n'a pas donnée."""
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from server.agents import graph as G
from server.agents import guardrails as R
from server.api import chat_stream
from server.core import config
from server.tools import catalog as tools

ARGS = {"category": "proprete", "description": "Dépôt sauvage au bout de la rue Victor-Hugo",
        "citizen_name": "Ana Lopez"}


class EmailLLM:
    """Agent Démarches simulé : propose les adresses données dans l'ordre, puis répond par un texte."""

    def __init__(self, *emails, final="Quelle est votre adresse e-mail complète ?"):
        self.emails, self.final, self.calls = list(emails), final, 0

    def bind(self, **_):
        return self

    def bind_tools(self, _tools, **_):
        return self

    def invoke(self, messages):
        if messages[0].content.startswith("Tu es le routeur"):
            return AIMessage('{"route": "demarche"}')
        last = messages[-1]
        if isinstance(last, ToolMessage) and last.status != "error":
            return AIMessage(f"C'est enregistré : {last.content}")
        if self.emails:
            self.calls += 1
            return AIMessage("", tool_calls=[{"name": "create_request", "id": f"c{self.calls}",
                                              "args": {**ARGS, "citizen_email": self.emails.pop(0)}}])
        return AIMessage(self.final)


def _turn(monkeypatch, tmp_path, llm, *questions):
    monkeypatch.setattr(config, "CRM_FILE", tmp_path / "demandes.json")
    monkeypatch.setattr(G, "llm", lambda: llm)
    graph, seen, result = G.build_graph(), [], None
    for q in questions:
        result = G.run_turn_traced(graph, q, "citoyen", "email", on_event=lambda node, item: seen.append(item))
    guardrails = [g for item in seen for g in R.guardrails_of(item)]
    return result, guardrails, len(tools.load_crm())


def test_invented_email_is_refused_and_asked_again(monkeypatch, tmp_path):
    result, guardrails, count = _turn(monkeypatch, tmp_path, EmailLLM("ana.lopez@exemple.com"),
                                      "Dépôt sauvage rue Victor-Hugo. Ana Lopez, mon e-mail est ana.lopez")
    assert guardrails == [R.GUARDRAIL_EMAIL]
    assert result.answer == "Quelle est votre adresse e-mail complète ?"  # le modèle redemande l'adresse
    assert count == 6  # aucune demande créée (historique fictif seul)


def test_harness_asks_itself_if_the_model_invents_again(monkeypatch, tmp_path):
    result, guardrails, count = _turn(monkeypatch, tmp_path, EmailLLM("ana@exemple.com", "ana@test.fr"),
                                      "Dépôt sauvage rue Victor-Hugo. Ana Lopez")
    assert result.answer == R.EMAIL_QUESTION and guardrails == [R.GUARDRAIL_EMAIL] and count == 6


def test_email_given_by_the_user_is_accepted(monkeypatch, tmp_path):
    result, guardrails, count = _turn(monkeypatch, tmp_path, EmailLLM("ana.lopez@example.com"),
                                      "Dépôt sauvage rue Victor-Hugo. Ana Lopez, Ana.Lopez@Example.com")
    assert guardrails == [] and count == 7 and "Demande créée" in result.answer  # casse ignorée


def test_email_given_in_an_earlier_turn_is_accepted(monkeypatch, tmp_path):
    llm = EmailLLM(final="Quel est le problème à signaler ?")
    monkeypatch.setattr(config, "CRM_FILE", tmp_path / "demandes.json")
    monkeypatch.setattr(G, "llm", lambda: llm)
    graph, seen = G.build_graph(), []  # même graphe : la mémoire du fil garde le premier message
    G.run_turn_traced(graph, "Bonjour, je suis Ana Lopez, ana@example.com", "citoyen", "fil", on_event=lambda n, i: None)
    llm.emails = ["ana@example.com"]
    G.run_turn_traced(graph, "Dépôt sauvage au bout de la rue Victor-Hugo", "citoyen", "fil",
                      on_event=lambda node, item: seen.append(item))
    assert [g for item in seen for g in R.guardrails_of(item)] == [] and len(tools.load_crm()) == 7


def test_only_create_request_is_checked():
    msgs = [HumanMessage("Où en est ma demande ?")]
    call = AIMessage("", tool_calls=[{"name": "get_request_status", "id": "s", "args": {"request_number": "x"}}])
    assert R.invented_emails(call, msgs) == []


def test_guardrail_is_streamed_with_its_explanation():
    blocked = R.refuse_invented_email(
        AIMessage("", tool_calls=[{"name": "create_request", "id": "c1",
                                   "args": {**ARGS, "citizen_email": "x@y.fr"}}]), ["x@y.fr"])
    events = chat_stream.step_events("agent_demarches", blocked[0])
    guardrail = next(data for name, data in events if name == "guardrail")
    assert guardrail.name == "email_non_fourni" and "redemandée" in guardrail.details
    assert blocked[1].status == "error" and "N'invente jamais" in blocked[1].content
