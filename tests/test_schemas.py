"""Formats d'échange validés par Pydantic : routeur, arguments des outils, CRM (LLM simulé, sans réseau)."""
import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.utils.function_calling import convert_to_openai_tool
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from pydantic import ValidationError

from server.agents import graph as G, guardrails as R
from server.core import config
from server.core.schemas import Demande, RouteDecision
from server.tools import catalog, crm, practical, search
from server.tools.errors import tool_argument_error


# ---------------------------------------------------------------- étape 1 : routeur en sortie structurée

class RouterLLM:
    """Répond au routeur avec un texte donné et retient les paramètres de sortie structurée reçus."""

    def __init__(self, raw="", fails=False):
        self.raw, self.fails, self.bound = raw, fails, {}

    def bind(self, **kwargs):
        self.bound = kwargs
        return self

    def bind_tools(self, _tools, **_):
        return self

    def invoke(self, messages):
        if self.fails:
            raise ConnectionError("serveur de modèles arrêté")
        if messages[0].content.startswith("Tu es le routeur"):
            return AIMessage(self.raw)
        return AIMessage("Réponse.")


def test_parse_route_validates_with_pydantic():
    assert G.parse_route('{"route": "demarche"}') == RouteDecision(route="demarche")
    assert G.parse_route('Voici : {"route": "info"} .').route == "info"  # texte autour toléré
    assert G.parse_route('{"route": "piscine"}') is None  # valeur hors liste
    assert G.parse_route('{"route": "info", "extra": 1}') is None  # champ inconnu refusé
    assert G.parse_route("info") is None


def test_router_sends_route_schema_to_model_server(monkeypatch):
    llm = RouterLLM('{"route": "info"}')
    monkeypatch.setattr(G, "llm", lambda: llm)
    assert G.router({"messages": [HumanMessage("Horaires ?")]}) == {"route": "info", "route_secours": False}
    assert llm.bound["response_format"]["json_schema"]["strict"] is True
    schema = llm.bound["response_format"]["json_schema"]["schema"]
    assert schema["properties"]["route"]["enum"] == ["info", "demarche", "hors_sujet"]
    assert schema["additionalProperties"] is False


def test_invalid_router_output_falls_back_to_rules_visibly(monkeypatch):
    monkeypatch.setattr(G, "llm", lambda: RouterLLM("je ne sais pas"))
    seen = []
    result = G.run_turn_traced(G.build_graph(), "Il y a un lampadaire en panne", "citoyen", "secours",
                               on_event=lambda node, item: seen.append((node, item)))
    assert ("routeur", "demarche") in seen  # route choisie par les règles
    assert ("routeur", R.ROUTE_FALLBACK_NOTICE) in seen  # et signalée dans la trace
    assert result.answer == "Réponse."


def test_router_falls_back_when_model_server_is_down(monkeypatch):
    monkeypatch.setattr(G, "llm", lambda: RouterLLM(fails=True))
    assert G.router({"messages": [HumanMessage("Il y a un lampadaire en panne")]}) == \
        {"route": "demarche", "route_secours": True}


# ---------------------------------------------------------------- étape 2 : arguments des outils

def test_tool_schemas_expose_allowed_values_to_the_model():
    params = convert_to_openai_tool(crm.create_request)["function"]["parameters"]
    assert params["properties"]["category"]["enum"][:2] == ["voirie", "proprete"]
    assert set(params["required"]) == {"category", "description", "citizen_name", "citizen_email"}
    search_args = convert_to_openai_tool(search.search_site)["function"]["parameters"]["properties"]
    assert "evenement" in search_args["content_type"]["enum"]


ALL_TOOLS = {t.name: t for t in catalog.CITIZEN_INFO_TOOLS + catalog.DEMARCHES_TOOLS + catalog.EDITORIAL_TOOLS}


@pytest.mark.parametrize("name", sorted(ALL_TOOLS))
def test_every_tool_argument_is_described_to_the_model(name):
    params = convert_to_openai_tool(ALL_TOOLS[name])["function"]["parameters"]["properties"]
    assert params and [arg for arg, spec in params.items() if not spec.get("description")] == []


def test_route_is_described_to_the_model():
    assert RouteDecision.model_json_schema()["properties"]["route"]["description"]


@pytest.mark.parametrize("name, arg", [("search_site", "updated_after"), ("query_content", "updated_before"),
                                       ("get_agenda", "start_date"), ("create_request", "citizen_email"),
                                       ("get_request_status", "request_number")])
def test_formats_are_sent_to_the_model(name, arg):
    params = convert_to_openai_tool(ALL_TOOLS[name])["function"]["parameters"]["properties"]
    assert params[arg].get("pattern")


@pytest.mark.parametrize("bad_date", ["12/01/2026", "2026-1-5", "demain"])
def test_date_arguments_keep_their_format_check(bad_date):
    with pytest.raises(ValidationError) as exc:
        search.search_site.args_schema(query="cantine", updated_after=bad_date)
    assert exc.value.errors()[0]["type"] == "string_pattern_mismatch"
    assert search.search_site.args_schema(query="cantine", updated_after=" 2026-01-05 ").updated_after == "2026-01-05"


def test_common_variants_are_accepted_then_normalized():
    assert "Aucun" in crm.get_request_status.invoke({"request_number": " vlm-2026-9999 "})
    assert practical.get_agenda.invoke({"category": "concert", "start_date": " 2027-01-01 "})  # espaces retirés
    assert "contenu" in search.query_content.invoke({"content_type": "Actualités"})  # -> "article"


def _run_tool_node(call: dict) -> ToolMessage:
    """Exécute un appel d'outil comme dans le graphe (un ToolNode LangGraph tourne dans un graphe)."""
    g = StateGraph(MessagesState)
    g.add_node("outils", ToolNode(catalog.DEMARCHES_TOOLS, handle_tool_errors=tool_argument_error))
    g.add_edge(START, "outils")
    g.add_edge("outils", END)
    return g.compile().invoke({"messages": [AIMessage("", tool_calls=[call])]})["messages"][-1]


def test_invalid_arguments_return_a_french_message_to_the_model():
    call = {"name": "create_request", "id": "c1", "args": {
        "category": "trottoir", "description": "Trou", "citizen_name": "Jean Test", "citizen_email": "pas-un-mail"}}
    out = _run_tool_node(call)
    assert out.status == "error" and out.content.startswith("Arguments refusés pour l'outil create_request")
    assert "category : valeur non autorisée" in out.content and "'urbanisme' ou 'autre'" in out.content
    assert "description : valeur vide ou trop courte" in out.content
    assert "citizen_email : format attendu, une adresse e-mail valide" in out.content


class SelfCorrectingLLM:
    """Agent Démarches : premier appel avec un e-mail invalide, puis correction après le message d'erreur."""

    def bind(self, **_):
        return self

    def bind_tools(self, _tools, **_):
        return self

    def invoke(self, messages):
        if messages[0].content.startswith("Tu es le routeur"):
            return AIMessage('{"route": "demarche"}')
        last = messages[-1]
        args = {"category": "voirie", "description": "Lampadaire en panne 12 rue Pasteur", "citizen_name": "Jean Test"}
        if not isinstance(last, ToolMessage):
            return AIMessage("", tool_calls=[{"name": "create_request", "id": "c1",
                                              "args": {**args, "citizen_email": "jean"}}])
        if last.status == "error":
            return AIMessage("", tool_calls=[{"name": "create_request", "id": "c2",
                                              "args": {**args, "citizen_email": "jean@example.com"}}])
        return AIMessage(f"C'est fait : {last.content}")


def test_agent_corrects_itself_after_refused_arguments(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "CRM_FILE", tmp_path / "demandes.json")
    monkeypatch.setattr(G, "llm", lambda: SelfCorrectingLLM())
    answer = G.run_turn(G.build_graph(), "Lampadaire en panne, Jean Test, jean@example.com", "citoyen",
                        "corrige")
    assert "Demande créée" in answer
    assert [d.email for d in crm.load_crm()][-1] == "jean@example.com"


def test_refused_search_does_not_count_as_reading_the_site():
    turn = [HumanMessage("Tarif cantine ?"),
            AIMessage("", tool_calls=[{"name": "search_site", "id": "s1", "args": {"query": "x"}}]),
            ToolMessage("Arguments refusés pour l'outil search_site", tool_call_id="s1", name="search_site",
                        status="error")]
    assert R.needs_fallback_search(turn) is True


# ---------------------------------------------------------------- étape 3 : fichier du CRM

def test_crm_file_is_validated_on_read_and_write(monkeypatch, tmp_path):
    crm_file = tmp_path / "demandes.json"
    monkeypatch.setattr(config, "CRM_FILE", crm_file)
    assert len(crm.load_crm()) == 6  # historique fictif validé
    crm.create_request.invoke({"category": "État civil", "description": "Copie d'acte de naissance",
                                 "citizen_name": "Ana Lopez", "citizen_email": "ana@example.com"})
    written = json.loads(crm_file.read_text(encoding="utf-8"))
    assert written[-1]["categorie"] == "etat_civil" and written[-1]["cree_le"].count(":") == 2
    assert Demande.model_validate(written[-1]).statut == "Nouvelle"


def test_corrupted_crm_file_stops_instead_of_being_overwritten(monkeypatch, tmp_path):
    crm_file = tmp_path / "demandes.json"
    crm_file.write_text('[{"numero": "pas-un-numero"}]', encoding="utf-8")
    monkeypatch.setattr(config, "CRM_FILE", crm_file)
    with pytest.raises(crm.CrmFileError):
        crm.load_crm()
    with pytest.raises(crm.CrmFileError):
        crm.create_request.invoke({"category": "voirie", "description": "Lampadaire en panne",
                                     "citizen_name": "Jean Test", "citizen_email": "jean@example.com"})
    assert crm_file.read_text(encoding="utf-8") == '[{"numero": "pas-un-numero"}]'


def test_demande_rejects_bad_records():
    base = {"numero": "VLM-2026-0001", "categorie": "voirie", "description": "d", "nom": "n",
            "email": "a@b.fr", "statut": "Nouvelle", "cree_le": "2026-12-01T10:00:00", "delai_cible": "15 jours"}
    assert Demande.model_validate(base).cree_le.year == 2026
    for field, bad in [("numero", "42"), ("categorie", "piscine"), ("email", "a@b")]:
        with pytest.raises(ValidationError):
            Demande.model_validate({**base, field: bad})
