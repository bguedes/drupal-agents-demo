"""Diffusion d'un tour de conversation en Server-Sent Events (SSE) : un événement par étape des agents.

Événements (champ `event`, données JSON dans `data`), décrits par les modèles Pydantic de app/schemas.py
(SSE_EVENTS) et publiés dans /openapi.json :
  start        {thread_id, mode}                      début du tour
  route        {node, route}                          décision du routeur (info, demarche, hors_sujet)
  tool_call    {node, name, args}                     un agent appelle un outil
  tool_result  {node, name, content}                  résultat de l'outil (tronqué ; console interne seulement,
                                                      le site public ne reçoit que le nom de l'outil)
  guardrail    {node, name, details}                  garde-fou du harness déclenché (recherche_de_repli,
                                                      liens_retires, routage_de_secours,
                                                      email_non_fourni, filtre_non_demande,
                                                      actualite_plus_recente, appel_outil_repare,
                                                      donnee_non_sourcee, telephone_corrige,
                                                      date_corrigee, bloc_outil_retire,
                                                      lien_repare)
  answer       {answer, thread_id, trace_id, trace_url}   réponse finale
  error        {message}                              échec (message générique, détails dans les journaux)

Le graphe LangGraph est synchrone : il tourne dans un thread, et ses étapes (callback on_event de run_turn_traced)
passent par une file vers le flux HTTP. Un commentaire « : ping » part toutes les 15 s pour garder la connexion
ouverte derrière un proxy pendant que le LLM réfléchit.
"""
from __future__ import annotations

import json
import logging
import queue
import threading
from collections.abc import Callable, Iterator

from langchain_core.messages import AIMessage, ToolMessage
from pydantic import BaseModel

from . import graph as G
from .schemas import (SSE_EVENTS, AnswerEvent, ErrorEvent, GuardrailEvent, RouteEvent, StartEvent, ToolCallEvent,
                      ToolResultEvent)

log = logging.getLogger("valmont.sse")

KEEPALIVE_SECONDS = 15
MAX_TOOL_RESULT_CHARS = 2000
ERROR_MESSAGE = "L'assistant est momentanément indisponible. Réessayez dans quelques instants."
EMPTY_ANSWER = "Je n'ai pas pu formuler de réponse. Pouvez-vous reformuler votre question ?"
_DONE = object()

# Explication de chaque garde-fou dans la trace (liens_retires : la liste des liens retirés)
GUARDRAIL_DETAILS = {
    G.GUARDRAIL_FALLBACK: "réponse sans lecture du site : recherche lancée par le harness",
    G.GUARDRAIL_EMAIL: "adresse e-mail absente des messages de l'usager : demande non créée, adresse redemandée",
    G.GUARDRAIL_REPAIRED: "appel d'outil écrit en texte par le modèle : converti en appel et exécuté",
}
# Garde-fous dont le détail est une liste rangée dans response_metadata
GUARDRAIL_LISTS = {G.GUARDRAIL_LINKS: "liens_retires", G.GUARDRAIL_FILTER: "filtres_retires",
                   G.GUARDRAIL_NEWER: G.NEWER_NEWS, G.GUARDRAIL_UNSOURCED: "donnees_non_sourcees",
                   G.GUARDRAIL_PHONE: "telephones_corriges", G.GUARDRAIL_DATE: "dates_corrigees",
                   G.GUARDRAIL_BLOCK: "blocs_outil_retires",
                   G.GUARDRAIL_LINK_REPAIRED: "liens_repares"}


def sse(event: str, data: BaseModel) -> str:
    """Un événement SSE ; son modèle doit être celui déclaré pour ce nom dans SSE_EVENTS. Les champs non
    renseignés (contenu d'un outil pour le site public) ne sont pas envoyés."""
    if not isinstance(data, SSE_EVENTS[event]):
        raise TypeError(f"Événement {event} : {type(data).__name__} au lieu de {SSE_EVENTS[event].__name__}")
    payload = json.dumps(data.model_dump(mode="json", exclude_unset=True), ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def step_events(node: str, item, with_results: bool = True) -> list[tuple[str, BaseModel]]:
    """Traduit une étape du graphe (route, garde-fou ou message) en événements SSE. Sans with_results, le contenu
    des résultats d'outils n'est pas diffusé (il peut contenir le suivi d'une demande du CRM)."""
    if isinstance(item, str):
        return [("route", RouteEvent(node=node, route=item))]
    if isinstance(item, G.GuardrailNotice):
        return [("guardrail", GuardrailEvent(node=node, name=item.name, details=item.details))]
    events: list[tuple[str, BaseModel]] = []
    meta = (item.response_metadata if isinstance(item, AIMessage) else getattr(item, "artifact", None)) or {}
    for name in G.guardrails_of(item):
        details = GUARDRAIL_DETAILS.get(name) or meta.get(GUARDRAIL_LISTS.get(name, ""), [])
        events.append(("guardrail", GuardrailEvent(node=node, name=name, details=details)))
    if isinstance(item, AIMessage):
        for call in item.tool_calls:
            events.append(("tool_call", ToolCallEvent(node=node, name=call["name"], args=call["args"])))
    elif isinstance(item, ToolMessage):
        result = ToolResultEvent(node=node, name=item.name)
        if with_results:
            content = item.content if isinstance(item.content, str) else json.dumps(item.content, ensure_ascii=False)
            result = ToolResultEvent(node=node, name=item.name, content=content[:MAX_TOOL_RESULT_CHARS])
        events.append(("tool_result", result))
    return events


def stream_turn(graph, question: str, mode: str, thread_id: str, *, release: Callable[[], None],
                finalize: Callable[[str], str] = lambda a: a,
                trace_url: Callable[[str | None], str | None] = lambda _: None,
                with_results: bool = False) -> Iterator[str]:
    """Lance le tour dans un thread et renvoie le générateur SSE. `release` libère le créneau LLM quand le graphe
    a fini, même si le client s'est déconnecté entre-temps ; le thread démarre ici, avant tout `yield`, pour qu'un
    client parti avant la lecture du flux ne bloque jamais le créneau. `finalize` post-traite la réponse (liens
    relatifs) ; `trace_url` donne le lien Langfuse à exposer ; `with_results` diffuse le contenu des outils."""
    events: queue.Queue = queue.Queue()

    def on_event(node, item) -> None:
        for event in step_events(node, item, with_results):
            events.put(event)

    def worker() -> None:
        try:
            result = G.run_turn_traced(graph, question, mode, thread_id, on_event=on_event)
            answer = finalize(result.answer or EMPTY_ANSWER)
            events.put(("answer", AnswerEvent(answer=answer, thread_id=thread_id, trace_id=result.trace_id,
                                              trace_url=trace_url(result.trace_id))))
        except Exception:  # serveur de modèles arrêté, modèle absent...
            log.exception("Échec de l'assistant (thread %s)", thread_id)
            events.put(("error", ErrorEvent(message=ERROR_MESSAGE)))
        finally:
            release()
            events.put(_DONE)

    try:
        threading.Thread(target=worker, name=f"tour-{thread_id[:8]}", daemon=True).start()
    except Exception:
        release()
        raise
    return _drain(events, thread_id, mode)


def _drain(events: queue.Queue, thread_id: str, mode: str) -> Iterator[str]:
    yield sse("start", StartEvent(thread_id=thread_id, mode=mode))
    while True:
        try:
            item = events.get(timeout=KEEPALIVE_SECONDS)
        except queue.Empty:
            yield ": ping\n\n"
            continue
        if item is _DONE:
            return
        yield sse(*item)
