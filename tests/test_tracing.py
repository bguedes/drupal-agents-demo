"""Traçabilité Langfuse : désactivée sans clés, et attributs de trace posés par le vrai SDK (exporteur en mémoire,
sans serveur Langfuse)."""
import json
import os
import sys
from pathlib import Path

os.environ["EMBED_MODEL"] = "fake"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from langchain_core.messages import AIMessage

from server.agents import graph as G
from server.agents.guardrails import GUARDRAIL_LINKS, GUARDRAIL_NEWER
from server.core import config, tracing


@pytest.fixture
def no_keys(monkeypatch):
    monkeypatch.setattr(config, "LANGFUSE_PUBLIC_KEY", "")
    monkeypatch.setattr(config, "LANGFUSE_SECRET_KEY", "")


@pytest.fixture(scope="module")
def _memory_client():
    """Un seul vrai client Langfuse pour le module (OpenTelemetry garde un état global), dont les spans vont
    dans une liste au lieu du serveur."""
    exporter = InMemorySpanExporter()
    lf = Langfuse(public_key="pk-lf-test", secret_key="sk-lf-test", base_url="http://127.0.0.1:9",
                  span_exporter=exporter, flush_at=1)
    yield lf, exporter
    lf.shutdown()


@pytest.fixture
def langfuse_memory(monkeypatch, _memory_client):
    lf, exporter = _memory_client
    lf.flush()  # spans du test précédent encore en attente d'envoi
    exporter.clear()
    monkeypatch.setattr(config, "LANGFUSE_PUBLIC_KEY", "pk-lf-test")
    monkeypatch.setattr(config, "LANGFUSE_SECRET_KEY", "sk-lf-test")
    monkeypatch.setattr(tracing, "client", lambda: lf)
    return lf, exporter


def test_env_values_may_be_quoted_like_docker_compose():
    assert config.parse_env_line('LANGFUSE_BASE_URL="http://localhost:3000"') == ("LANGFUSE_BASE_URL", "http://localhost:3000")
    assert config.parse_env_line("CLE='a b'") == ("CLE", "a b")
    assert config.parse_env_line("CLE=sans guillemets") == ("CLE", "sans guillemets")
    assert config.parse_env_line('CLE="') == ("CLE", '"')
    assert config.parse_env_line("# commentaire") is None and config.parse_env_line("") is None


def test_disabled_without_keys_changes_nothing(no_keys):
    assert not tracing.enabled()
    with tracing.trace_turn("Horaires ?", "citoyen", "t1") as turn:
        assert turn.trace_id is None and turn.callbacks == []
    assert tracing.trace_url("a" * 32) is None
    assert tracing.record_feedback("a" * 32, True) is False


def test_turn_trace_carries_session_user_route_and_guardrails(langfuse_memory):
    lf, exporter = langfuse_memory
    with tracing.trace_turn("Quel est le nom du maire ?", "citoyen", "fil-42") as turn:
        assert len(turn.trace_id) == 32 and len(turn.callbacks) == 1
        turn.route, turn.guardrails, turn.answer = "info", ["recherche_de_repli"], "Mme Hélène Marchal."
    lf.flush()
    root = next(s for s in exporter.get_finished_spans() if s.name == "assistant-citoyen")
    attrs = dict(root.attributes)
    assert format(root.context.trace_id, "032x") == turn.trace_id
    assert attrs["session.id"] == "fil-42" and attrs["user.id"] == "citoyen"
    tags = attrs["langfuse.trace.tags"]
    assert {"citoyen", "info", "garde-fou:recherche_de_repli"} <= set(tags)
    assert json.loads(attrs["langfuse.trace.metadata.route"]) == "info"  # SDK v5 : valeurs sérialisées en JSON
    assert json.loads(attrs["langfuse.observation.output"]) == {"reponse": "Mme Hélène Marchal."}


@pytest.mark.parametrize("guardrails, level", [
    ([], "DEFAULT"),
    ([GUARDRAIL_NEWER], "DEFAULT"),  # complément de recherche : le modèle n'est pas en cause
    ([GUARDRAIL_LINKS], "WARNING"),
    ([GUARDRAIL_NEWER, GUARDRAIL_LINKS], "WARNING"),
])
def test_warning_level_only_when_a_guardrail_corrects_the_model(langfuse_memory, guardrails, level):
    lf, exporter = langfuse_memory
    with tracing.trace_turn("q", "citoyen", "t") as turn:
        turn.guardrails = guardrails
    lf.flush()
    root = next(s for s in exporter.get_finished_spans() if s.name == "assistant-citoyen")
    assert root.attributes["langfuse.observation.level"] == level
    assert {f"garde-fou:{g}" for g in guardrails} <= set(root.attributes["langfuse.trace.tags"])


def test_error_is_flagged_on_trace_and_reraised(langfuse_memory):
    lf, exporter = langfuse_memory
    with pytest.raises(RuntimeError):
        with tracing.trace_turn("q", "citoyen", "t"):
            raise RuntimeError("LM Studio arrêté")
    lf.flush()
    root = next(s for s in exporter.get_finished_spans() if s.name == "assistant-citoyen")
    assert root.attributes["langfuse.observation.level"] == "ERROR"


def test_feedback_score_validates_trace_id(langfuse_memory, monkeypatch):
    scores = []
    lf, _ = langfuse_memory
    monkeypatch.setattr(lf, "create_score", lambda **kw: scores.append(kw))
    assert tracing.record_feedback("pas-un-id", True) is False
    assert tracing.record_feedback("b" * 32, False, "Réponse incomplète") is True
    assert scores == [{"trace_id": "b" * 32, "name": "retour-usager", "value": 0, "data_type": "BOOLEAN",
                       "comment": "Réponse incomplète", "score_id": f"{'b' * 32}-retour-usager"}]


def test_callback_failure_never_breaks_a_turn(langfuse_memory, monkeypatch):
    import langfuse.langchain

    class Broken:
        def __init__(self, *a, **kw):
            raise RuntimeError("callback en panne")

    monkeypatch.setattr(langfuse.langchain, "CallbackHandler", Broken)
    with tracing.trace_turn("q", "citoyen", "t") as turn:
        assert turn.trace_id is None and turn.callbacks == []


def test_langfuse_down_never_breaks_a_turn(monkeypatch):
    monkeypatch.setattr(config, "LANGFUSE_PUBLIC_KEY", "pk")
    monkeypatch.setattr(config, "LANGFUSE_SECRET_KEY", "sk")

    def broken():
        raise ConnectionError("Langfuse injoignable")

    monkeypatch.setattr(tracing, "client", broken)
    with tracing.trace_turn("q", "citoyen", "t") as turn:
        assert turn.trace_id is None
    assert tracing.trace_url("c" * 32) is None and tracing.record_feedback("c" * 32, True) is False


# ---------------------------------------------------------------- observations « guardrail »

class ScriptedLLM:
    """Modèle simulé : le routeur choisit `route`, puis l'agent donne ses réponses dans l'ordre."""

    def __init__(self, route, *answers):
        self.route, self.answers = route, list(answers)

    def bind(self, **_):
        return self

    def bind_tools(self, _tools, **_):
        return self

    def invoke(self, messages):
        return AIMessage(self.route) if messages[0].content.startswith("Tu es le routeur") else self.answers.pop(0)


def _guardrail_spans(langfuse_memory, monkeypatch, llm, question, mode="citoyen"):
    """Joue un tour tracé ; renvoie {nom : (étape parente, input, output, niveau)} des observations « guardrail »."""
    lf, exporter = langfuse_memory
    monkeypatch.setattr(G, "llm", lambda: llm)
    result = G.run_turn_traced(G.build_graph(), question, mode, "garde-fous")
    lf.flush()
    spans = exporter.get_finished_spans()
    names = {s.context.span_id: s.name for s in spans}
    assert {format(s.context.trace_id, "032x") for s in spans} == {result.trace_id}  # aucune trace orpheline
    return {s.name: (names[s.parent.span_id], s.attributes["langfuse.observation.input"],
                     s.attributes["langfuse.observation.output"], s.attributes["langfuse.observation.level"])
            for s in spans if s.attributes.get("langfuse.observation.type") == "guardrail"}


def test_answer_guardrails_are_observed_with_before_and_after(langfuse_memory, monkeypatch):
    draft = "Voir http://localhost:8081/inventee ou le 01 99 99 99 99."
    seen = _guardrail_spans(langfuse_memory, monkeypatch, ScriptedLLM('{"route": "info"}', AIMessage("De mémoire."),
                                                                      AIMessage(draft)), "Tarif de la cantine ?")
    parent, before, after, level = seen["recherche_de_repli"]
    assert (parent, before, level) == ("model", "De mémoire.", "WARNING")  # réponse écartée, visible dans la trace
    assert json.loads(after) == [{"name": "search_site", "args": {"query": "Tarif de la cantine ?"}}]
    # Un garde-fou par observation : chacun montre sa seule correction, dans l'ordre d'application
    _, before, links_after, _ = seen["liens_retires"]
    assert before == draft and "inventee" not in links_after and "01 99 99 99 99" in links_after
    _, before, after, _ = seen["telephone_corrige"]
    assert before == links_after and "01 99 99 99 99" not in after


def test_tool_call_guardrails_are_observed(langfuse_memory, monkeypatch):
    def call(**args):
        return AIMessage("", tool_calls=[{"name": "search_site", "id": f"c{len(args)}", "args": args}])
    llm = ScriptedLLM('{"route": "info"}', call(query="cantine", service="Sport"), call(query="x"), AIMessage("Voilà."))
    seen = _guardrail_spans(langfuse_memory, monkeypatch, llm, "Tarif de la cantine ?")
    _, before, after, _ = seen["filtre_non_demande"]
    assert json.loads(before)[0]["args"] == {"query": "cantine", "service": "Sport"}
    assert json.loads(after)[0]["args"] == {"query": "cantine"}
    parent, _, after, _ = seen["arguments_refuses"]
    assert parent == "tools" and after.startswith("Arguments refusés pour l'outil search_site")


def test_invented_email_and_router_fallback_are_observed(langfuse_memory, monkeypatch):
    create = AIMessage("", tool_calls=[{"name": "create_request", "id": "c1", "args": {
        "category": "voirie", "description": "Lampadaire en panne", "citizen_name": "Ana", "citizen_email": "ana@x.fr"}}])
    llm = ScriptedLLM("n'importe quoi", create, AIMessage("Quelle est votre adresse ?"))
    seen = _guardrail_spans(langfuse_memory, monkeypatch, llm, "Je veux signaler un lampadaire en panne")
    assert seen["routage_de_secours"] == ("routeur", "n'importe quoi", "demarche", "WARNING")
    parent, before, after, _ = seen["email_non_fourni"]
    assert parent == "model" and "ana@x.fr" in before and json.loads(after)[0].startswith("Refusé par le harness")


def test_guardrail_outside_a_turn_creates_no_trace(langfuse_memory):
    lf, exporter = langfuse_memory
    tracing.record_guardrail("liens_retires", "avant", "après")
    lf.flush()
    assert exporter.get_finished_spans() == ()


def test_guardrail_recording_failure_never_breaks_a_turn(langfuse_memory, monkeypatch):
    lf, _ = langfuse_memory

    def broken(**_):
        raise ConnectionError("Langfuse injoignable")

    with tracing.trace_turn("q", "citoyen", "t"):
        monkeypatch.setattr(lf, "start_observation", broken)
        tracing.record_guardrail("liens_retires", "avant", "après")


def test_turn_inside_an_experiment_joins_its_trace(langfuse_memory):
    """scripts/evaluer.py : les scores de la question et la trace de l'agent sont au même endroit."""
    lf, exporter = langfuse_memory
    with lf.start_as_current_observation(name="experiment-item-run") as item:
        with tracing.trace_turn("q", "citoyen", "t") as turn:
            assert turn.trace_id == item.trace_id
    lf.flush()
    root = next(s for s in exporter.get_finished_spans() if s.name == "assistant-citoyen")
    assert format(root.parent.span_id, "016x") == item.id
