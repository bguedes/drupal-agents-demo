"""Les garde-fous des trois agents écrits en middleware LangChain v1 (create_agent).

Chaque garde-fou est une classe qui enveloppe l'appel au modèle (wrap_model_call) ou à un outil (wrap_tool_call) ;
create_agent construit la boucle « modèle -> outils -> modèle » de chaque agent et compose ses middlewares dans
l'ordre de la liste (la première est la plus extérieure : elle voit la requête en premier, la réponse en dernier).

Les règles métier sont dans server/agents/guardrails.py (et server/tools/site_checks.py pour les liens et les
téléphones) ; ici, seulement le
moment où elles s'appliquent. Chaque garde-fou déclenché est marqué dans response_metadata (relu par
guardrails.guardrails_of pour le flux SSE) et enregistré dans Langfuse avec l'avant et l'après.

    agent_info       FenetreHistorique > [réponse finale] > RechercheDeRepli > [communs]
    agent_demarches  FenetreHistorique > [réponse finale] > EmailNonFourni > [communs]
    agent_editorial  FenetreHistorique > DonneesNonSourcees > [réponse finale] > [communs]
    [réponse finale] TelephonesVerifies > LiensInconnusRetires > LiensRepares > BlocsOutilRetires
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

from ..core.tracing import record_guardrail
from ..tools.catalog import CITIZEN_INFO_TOOLS, DEMARCHES_TOOLS, EDITORIAL_TOOLS
from ..tools.errors import tool_argument_error
from ..tools.search import search_site
from ..tools.site_checks import repair_links, sanitize_links, sanitize_phones
from .guardrails import (EMAIL_QUESTION, GUARDRAIL_DETAILS, GUARDRAIL_EMAIL, GUARDRAIL_FALLBACK, correct_month_dates,
                         details_of, drop_unrequested_filters, flag_unsourced_dates, guardrails_of, invented_emails,
                         needs_fallback_search, recent_messages, refuse_invented_email, repair_text_tool_call,
                         strip_tool_blocks, turn_messages)

Handler = Callable[[ModelRequest], ModelResponse]


def _as_response(result) -> ModelResponse:
    """Un middleware intérieur peut renvoyer un simple AIMessage : on travaille toujours sur un ModelResponse."""
    return result if isinstance(result, ModelResponse) else ModelResponse(result=[result])


def _question(request: ModelRequest) -> str:
    """Question de l'usager pour ce tour (l'état complet, pas la fenêtre d'historique envoyée au modèle)."""
    return turn_messages(request.state["messages"])[0].content


def _apercu(message: AIMessage):
    """Ce que montre Langfuse avant et après un garde-fou : les appels d'outils demandés, ou le texte."""
    return [{"name": c["name"], "args": c["args"]} for c in message.tool_calls] or message.content


class _CorrigeReponse(AgentMiddleware):
    """Base des garde-fous qui corrigent la réponse du modèle (le dernier message renvoyé). Chaque garde-fou
    déclenché devient une observation Langfuse."""

    def corriger(self, response: AIMessage, request: ModelRequest) -> AIMessage:
        raise NotImplementedError

    def wrap_model_call(self, request: ModelRequest, handler: Handler) -> ModelResponse:
        result = _as_response(handler(request))
        *before, last = result.result
        original, known = _apercu(last), guardrails_of(last)
        corrected = self.corriger(last, request)
        for name in guardrails_of(corrected):
            if name not in known:
                record_guardrail(name, original, _apercu(corrected), details_of(corrected, name))
        return ModelResponse(result=[*before, corrected], structured_response=result.structured_response)


# ---------------------------------------------------------------- communs aux trois agents

class FenetreHistorique(AgentMiddleware):
    """N'envoie au modèle que les derniers messages de la conversation (guardrails.recent_messages)."""

    def wrap_model_call(self, request: ModelRequest, handler: Handler) -> ModelResponse:
        return handler(request.override(messages=recent_messages(request.messages)))


class AppelOutilEcritEnTexte(_CorrigeReponse):
    """appel_outil_repare : un appel d'outil écrit dans le texte devient un vrai appel."""

    def corriger(self, response, request):
        return repair_text_tool_call(response, {t.name for t in request.tools if hasattr(t, "name")})


class FiltresNonDemandes(_CorrigeReponse):
    """filtre_non_demande : retire les filtres de recherche (search_site) et le seuil d'ancienneté
    (list_stale_content) que la question ne justifie pas."""

    def corriger(self, response, request):
        return drop_unrequested_filters(response, _question(request))


class DatesDeMois(_CorrigeReponse):
    """date_corrigee : recalcule la date d'un filtre « depuis octobre »."""

    def corriger(self, response, request):
        return correct_month_dates(response, _question(request))


class BlocsOutilRetires(_CorrigeReponse):
    """bloc_outil_retire : retire de la réponse finale les faux blocs <tool_response> écrits par le modèle."""

    def corriger(self, response, request):
        return strip_tool_blocks(response)


class _TexteVerifie(_CorrigeReponse):
    """Base des garde-fous qui vérifient le texte de la réponse finale sur les contenus du site
    (server/tools/site_checks.py)."""
    cle: str  # clé de response_metadata, voir guardrails.METADATA_KEYS

    @staticmethod
    def verifier(text: str) -> tuple[str, list[str]]:
        raise NotImplementedError

    def corriger(self, response, request):
        if response.tool_calls or not isinstance(response.content, str):
            return response
        response.content, corrections = self.verifier(response.content)
        if corrections:
            response.response_metadata[self.cle] = corrections
        return response


class LiensRepares(_TexteVerifie):
    """lien_repare : un lien abîmé dont le chemin désigne une seule page du site est réparé."""
    cle, verifier = "liens_repares", staticmethod(repair_links)


class LiensInconnusRetires(_TexteVerifie):
    """liens_retires : un lien qui ne mène pas à un contenu réel du site est retiré."""
    cle, verifier = "liens_retires", staticmethod(sanitize_links)


class TelephonesVerifies(_TexteVerifie):
    """telephone_corrige : un numéro absent du site est complété s'il est tronqué sans ambiguïté, remplacé par
    l'accueil de la mairie s'il peut désigner plusieurs services, retiré s'il est inconnu."""
    cle, verifier = "telephones_corriges", staticmethod(sanitize_phones)


class ArgumentsRefuses(AgentMiddleware):
    """Arguments refusés par le schéma Pydantic de l'outil : le modèle reçoit l'explication de
    tools.errors.tool_argument_error (comme handle_tool_errors du ToolNode, que create_agent n'expose pas)."""

    def wrap_tool_call(self, request: ToolCallRequest, handler):
        call, schema = request.tool_call, getattr(request.tool, "args_schema", None)
        if isinstance(schema, type) and issubclass(schema, BaseModel):
            try:
                schema.model_validate(call["args"])
            except ValidationError as exc:
                error = ToolInvocationError(call["name"], exc, call["args"], exc.errors())
                explanation = tool_argument_error(error)
                record_guardrail("arguments_refuses", {"name": call["name"], "args": call["args"]}, explanation)
                return ToolMessage(explanation, tool_call_id=call["id"], name=call["name"], status="error")
        return handler(request)


# ---------------------------------------------------------------- propres à un agent

class RechercheDeRepli(AgentMiddleware):
    """Agent Info. recherche_de_repli : le modèle allait répondre sans avoir lu le site pendant ce tour. Le harness
    lance search_site avec la question de l'usager, puis redonne la main au modèle (sa première réponse est écartée)."""

    def wrap_model_call(self, request: ModelRequest, handler: Handler) -> ModelResponse:
        result = _as_response(handler(request))
        if result.result[-1].tool_calls or not needs_fallback_search(request.state["messages"]):
            return result
        question, call_id = _question(request), f"repli_{uuid.uuid4().hex[:8]}"
        record_guardrail(GUARDRAIL_FALLBACK, _apercu(result.result[-1]),
                         [{"name": "search_site", "args": {"query": question}}], GUARDRAIL_DETAILS[GUARDRAIL_FALLBACK])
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
        invented = invented_emails(result.result[-1], conversation)
        if not invented:
            return result
        extra = refuse_invented_email(result.result[-1], invented)
        record_guardrail(GUARDRAIL_EMAIL, _apercu(result.result[-1]), [m.content for m in extra[1:]],
                         GUARDRAIL_DETAILS[GUARDRAIL_EMAIL])
        second = _as_response(handler(request.override(messages=[*request.messages, *extra])))
        response = second.result[-1]
        if invented_emails(response, conversation) or response.tool_calls:
            record_guardrail(GUARDRAIL_EMAIL, _apercu(response), EMAIL_QUESTION,
                             "le modèle n'a pas redemandé l'adresse : question posée par le harness")
            response = AIMessage(EMAIL_QUESTION)
        return ModelResponse(result=[*extra, response], structured_response=second.structured_response)


class DonneesNonSourcees(_CorrigeReponse):
    """Agent Éditorial. donnee_non_sourcee : signale dans la réponse les dates qu'aucune source du tour ne contient,
    sans modifier le texte proposé."""

    def corriger(self, response, request):
        return flag_unsourced_dates(response, turn_messages(request.state["messages"]))


# ---------------------------------------------------------------- les agents

def _communs() -> list[AgentMiddleware]:
    """Garde-fous les plus proches du modèle, dans le même ordre pour les trois agents."""
    return [DatesDeMois(), FiltresNonDemandes(), AppelOutilEcritEnTexte(), ArgumentsRefuses()]


def _reponse_finale() -> list[AgentMiddleware]:
    """Vérifications du texte de la réponse : blocs d'outil, puis liens réparés, liens retirés, téléphones."""
    return [TelephonesVerifies(), LiensInconnusRetires(), LiensRepares(), BlocsOutilRetires()]


def _agent(model, prompt: str, tools: list, middleware: list[AgentMiddleware]):
    """Sous-graphe « model <-> tools » de create_agent, ajouté au graphe sous le nom de l'agent."""
    return create_agent(model, tools, system_prompt=prompt,
                        middleware=[FenetreHistorique(), *middleware, *_communs()])


def info_agent(model, prompt: str):
    return _agent(model, prompt, CITIZEN_INFO_TOOLS, [*_reponse_finale(), RechercheDeRepli()])


def demarches_agent(model, prompt: str):
    return _agent(model, prompt, DEMARCHES_TOOLS, [*_reponse_finale(), EmailNonFourni()])


def editorial_agent(model, prompt: str):
    return _agent(model, prompt, EDITORIAL_TOOLS, [DonneesNonSourcees(), *_reponse_finale()])
