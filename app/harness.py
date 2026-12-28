"""Prototype : les garde-fous des trois agents écrits en middleware LangChain v1 (create_agent).

Chaque garde-fou est une classe qui enveloppe l'appel au modèle (wrap_model_call) ou à un outil (wrap_tool_call) ;
create_agent construit la boucle « modèle -> outils -> modèle » de chaque agent et compose ses middlewares dans
l'ordre de la liste (la première est la plus extérieure : elle voit la requête en premier, la réponse en dernier).

La logique métier ne change pas : chaque middleware appelle les fonctions de graph.py et de tools.py, et marque
toujours response_metadata comme avant (graph.guardrails_of, le flux SSE et Langfuse lisent les mêmes clés).

    agent_info       FenetreHistorique > LiensEtTelephones > BlocsOutilRetires > RechercheDeRepli > [communs]
    agent_demarches  FenetreHistorique > LiensEtTelephones > BlocsOutilRetires > EmailNonFourni   > [communs]
    agent_editorial  FenetreHistorique > DonneesNonSourcees > LiensEtTelephones > BlocsOutilRetires > [communs]
    [communs]        DatesDeMois > FiltresNonDemandes > AppelOutilEcritEnTexte > modèle ; ArgumentsRefuses > outil
"""
from __future__ import annotations

import uuid
from collections.abc import Callable

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse, ToolCallRequest
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.prebuilt.tool_node import ToolInvocationError
from pydantic import BaseModel, ValidationError

from . import graph as G
from .tool_schemas import tool_argument_error
from .tools import (CITIZEN_INFO_TOOLS, DEMARCHES_TOOLS, EDITORIAL_TOOLS, repair_links, sanitize_links,
                    sanitize_phones, search_site)

Handler = Callable[[ModelRequest], ModelResponse]


def _as_response(result) -> ModelResponse:
    """Un middleware intérieur peut renvoyer un simple AIMessage : on travaille toujours sur un ModelResponse."""
    return result if isinstance(result, ModelResponse) else ModelResponse(result=[result])


def _question(request: ModelRequest) -> str:
    """Question de l'usager pour ce tour (l'état complet, pas la fenêtre d'historique envoyée au modèle)."""
    return G._turn_messages(request.state["messages"])[0].content


class _CorrigeReponse(AgentMiddleware):
    """Base des garde-fous qui corrigent la réponse du modèle (le dernier message renvoyé)."""

    def corriger(self, response: AIMessage, request: ModelRequest) -> AIMessage:
        raise NotImplementedError

    def wrap_model_call(self, request: ModelRequest, handler: Handler) -> ModelResponse:
        result = _as_response(handler(request))
        *before, last = result.result
        return ModelResponse(result=[*before, self.corriger(last, request)],
                             structured_response=result.structured_response)


# ---------------------------------------------------------------- communs aux trois agents

class FenetreHistorique(AgentMiddleware):
    """N'envoie au modèle que les derniers messages de la conversation (graph._recent)."""

    def wrap_model_call(self, request: ModelRequest, handler: Handler) -> ModelResponse:
        return handler(request.override(messages=G._recent(request.messages)))


class AppelOutilEcritEnTexte(_CorrigeReponse):
    """appel_outil_repare : un appel d'outil écrit dans le texte devient un vrai appel."""

    def corriger(self, response, request):
        return G._repair_text_tool_call(response, {t.name for t in request.tools if hasattr(t, "name")})


class FiltresNonDemandes(_CorrigeReponse):
    """filtre_non_demande : retire les filtres de recherche (search_site) et le seuil d'ancienneté
    (list_stale_content) que la question ne justifie pas."""

    def corriger(self, response, request):
        return G._drop_unrequested_filters(response, _question(request))


class DatesDeMois(_CorrigeReponse):
    """date_corrigee : recalcule la date d'un filtre « depuis octobre »."""

    def corriger(self, response, request):
        return G._correct_month_dates(response, _question(request))


class BlocsOutilRetires(_CorrigeReponse):
    """bloc_outil_retire : retire de la réponse finale les faux blocs <tool_response> écrits par le modèle."""

    def corriger(self, response, request):
        return G._strip_tool_blocks(response)


class LiensEtTelephones(_CorrigeReponse):
    """lien_repare, liens_retires, telephone_corrige : liens et numéros vérifiés sur les contenus du site."""

    def corriger(self, response, request):
        if response.tool_calls or not isinstance(response.content, str):
            return response
        response.content, repaired = repair_links(response.content)
        if repaired:
            response.response_metadata["liens_repares"] = repaired
        response.content, removed = sanitize_links(response.content)
        if removed:
            response.response_metadata["liens_retires"] = removed
        response.content, phones = sanitize_phones(response.content)
        if phones:
            response.response_metadata["telephones_corriges"] = phones
        return response


class ArgumentsRefuses(AgentMiddleware):
    """Arguments refusés par le schéma Pydantic de l'outil : le modèle reçoit l'explication de
    tool_schemas.tool_argument_error (comme handle_tool_errors du ToolNode, que create_agent n'expose pas)."""

    def wrap_tool_call(self, request: ToolCallRequest, handler):
        call, schema = request.tool_call, getattr(request.tool, "args_schema", None)
        if isinstance(schema, type) and issubclass(schema, BaseModel):
            try:
                schema.model_validate(call["args"])
            except ValidationError as exc:
                error = ToolInvocationError(call["name"], exc, call["args"], exc.errors())
                return ToolMessage(tool_argument_error(error), tool_call_id=call["id"], name=call["name"],
                                   status="error")
        return handler(request)


# ---------------------------------------------------------------- propres à un agent

class RechercheDeRepli(AgentMiddleware):
    """Agent Info. recherche_de_repli : le modèle allait répondre sans avoir lu le site pendant ce tour. Le harness
    lance search_site avec la question de l'usager, puis redonne la main au modèle (sa première réponse est écartée)."""

    def wrap_model_call(self, request: ModelRequest, handler: Handler) -> ModelResponse:
        result = _as_response(handler(request))
        if result.result[-1].tool_calls or not G._needs_fallback_search(request.state["messages"]):
            return result
        question, call_id = _question(request), f"repli_{uuid.uuid4().hex[:8]}"
        extra = [AIMessage("", tool_calls=[{"name": "search_site", "args": {"query": question}, "id": call_id}],
                           response_metadata={"repli_harness": True}),
                 search_site.invoke({"type": "tool_call", "id": call_id, "name": "search_site",
                                     "args": {"query": question}})]
        second = _as_response(handler(request.override(messages=[*request.messages, *extra])))
        return ModelResponse(result=[*extra, *second.result], structured_response=second.structured_response)


class EmailNonFourni(AgentMiddleware):
    """Agent Démarches. email_non_fourni : le modèle allait créer une demande avec une adresse que l'usager n'a pas
    donnée. L'appel est refusé et le modèle doit redemander l'adresse ; s'il en invente encore une (ou appelle un
    autre outil), le harness pose lui-même la question à l'usager."""

    def wrap_model_call(self, request: ModelRequest, handler: Handler) -> ModelResponse:
        result = _as_response(handler(request))
        conversation = request.state["messages"]
        invented = G._invented_emails(result.result[-1], conversation)
        if not invented:
            return result
        extra = G._refuse_invented_email(result.result[-1], invented)
        second = _as_response(handler(request.override(messages=[*request.messages, *extra])))
        response = second.result[-1]
        if G._invented_emails(response, conversation) or response.tool_calls:
            response = AIMessage(G.EMAIL_QUESTION)
        return ModelResponse(result=[*extra, response], structured_response=second.structured_response)


class DonneesNonSourcees(_CorrigeReponse):
    """Agent Éditorial. donnee_non_sourcee : signale dans la réponse les dates qu'aucune source du tour ne contient,
    sans modifier le texte proposé."""

    def corriger(self, response, request):
        return G._flag_unsourced_dates(response, G._turn_messages(request.state["messages"]))


# ---------------------------------------------------------------- les agents

def _communs() -> list[AgentMiddleware]:
    """Garde-fous les plus proches du modèle, dans le même ordre pour les trois agents."""
    return [DatesDeMois(), FiltresNonDemandes(), AppelOutilEcritEnTexte(), ArgumentsRefuses()]


def _agent(prompt: str, tools: list, middleware: list[AgentMiddleware]):
    """Sous-graphe « model <-> tools » de create_agent, ajouté au graphe sous le nom de l'agent."""
    return create_agent(G.llm(), tools, system_prompt=prompt, middleware=[FenetreHistorique(), *middleware,
                                                                          *_communs()])


def info_agent():
    return _agent(G.INFO_PROMPT, CITIZEN_INFO_TOOLS, [LiensEtTelephones(), BlocsOutilRetires(), RechercheDeRepli()])


def demarches_agent():
    return _agent(G.DEMARCHES_PROMPT, DEMARCHES_TOOLS, [LiensEtTelephones(), BlocsOutilRetires(), EmailNonFourni()])


def editorial_agent():
    return _agent(G.EDITORIAL_PROMPT, EDITORIAL_TOOLS,
                  [DonneesNonSourcees(), LiensEtTelephones(), BlocsOutilRetires()])
