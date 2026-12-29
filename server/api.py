"""API FastAPI du site de Valmont-sur-Seine : contenus Drupal pour le front React, et assistant en SSE.

    uvicorn server.api:app --port 8000          (documentation interactive : http://localhost:8000/docs)

Le front ne parle qu'à cette API, jamais directement à Drupal : les règles d'affichage (rubriques,
alertes, démarches) sont dans server/content.py et resservent aux agents.

Routes publiques : contenus, POST /api/chat (mode citoyen, réponse en SSE), POST /api/feedback, GET /api/health.
Routes internes, protégées par le jeton API_ADMIN_TOKEN (en-tête « Authorization: Bearer ... ») et désactivées
sans lui : mode éditorial du chat, POST /api/reindex, GET /api/requests (le CRM contient des données personnelles).
"""
from __future__ import annotations

import hmac
import logging
import os
import re
import threading
import time
import uuid
from collections import deque
from datetime import date
from functools import lru_cache
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import StreamingResponse
from pydantic.json_schema import models_json_schema
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import chat_stream, config, content, tools, tracing
from . import graph as G
from .schemas import SSE_EVENTS, Demande

log = logging.getLogger("valmont.api")

MAX_QUESTION_CHARS = 1000
MAX_PAGE_SIZE = 50
# Identifiants de conversation générés par le serveur (uuid4 hex) : impossibles à deviner, donc à partager par erreur
THREAD_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
ALIAS_PATTERN = re.compile(r"^/[A-Za-z0-9/_.%~-]{1,200}$")
# Protection du LLM local (coûteux) : requêtes par minute et par adresse, et exécutions simultanées
CHAT_PER_MINUTE = int(os.getenv("CHAT_PER_MINUTE", "10"))
CHAT_CONCURRENCY = int(os.getenv("CHAT_CONCURRENCY", "2"))
FEEDBACK_PER_MINUTE = 30
MAX_REQUESTS_LISTED = 100
# Jeton des routes internes (console de démo, copilote éditorial) ; vide = routes internes désactivées
ADMIN_TOKEN = os.getenv("API_ADMIN_TOKEN", "")
DRUPAL_DOWN = "Les contenus du site sont momentanément indisponibles."

app = FastAPI(title="Valmont-sur-Seine - API du site")

# Origines autorisées (front servi ailleurs que via le proxy Vite), séparées par des virgules
_origins = [o.strip() for o in os.getenv("FRONT_ORIGINS", "").split(",") if o.strip()]
if _origins:
    app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type"])

store = content.NodeStore()


class RateLimiter:
    """Fenêtre glissante d'une minute par clé (adresse IP). En mémoire : suffisant pour un seul processus."""

    def __init__(self, per_minute: int, clock=time.monotonic):
        self._per_minute, self._clock = per_minute, clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = self._clock()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] > 60:
                hits.popleft()
            if len(hits) >= self._per_minute:
                return False
            hits.append(now)
            if len(self._hits) > 10_000:  # borne mémoire : on oublie les clés inactives
                self._hits = {k: v for k, v in self._hits.items() if v and now - v[-1] <= 60}
            return True


chat_limiter = RateLimiter(CHAT_PER_MINUTE)
feedback_limiter = RateLimiter(FEEDBACK_PER_MINUTE)
llm_slots = threading.BoundedSemaphore(CHAT_CONCURRENCY)


# ---------------------------------------------------------------- modèles

Bundle = Literal["page", "article", "faq", "evenement", "publication"]  # types Drupal lus (config.DRUPAL_BUNDLES)


class TeaserOut(BaseModel):
    nid: int
    bundle: Bundle
    title: str
    alias: str
    changed: date
    category: str
    excerpt: str
    tags: list[str]


class DetailOut(BaseModel):
    # Les champs à valeur par défaut sont toujours présents dans la réponse : obligatoires dans le schéma publié
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    nid: int
    bundle: Bundle
    title: str
    alias: str
    changed: date
    category: str
    body_html: str
    tags: list[str]
    service: str
    horaires: str
    meta_description: str
    date_start: date | None = None
    date_end: date | None = None
    place: str = ""
    issue_number: int | None = None
    period: str = ""
    published: date | None = None


class Page(BaseModel):
    items: list[TeaserOut]
    total: int
    limit: int
    offset: int


class EventOut(BaseModel):
    nid: int
    title: str
    alias: str
    category: str
    excerpt: str
    date_start: date
    date_end: date | None
    place: str


class EventPage(BaseModel):
    items: list[EventOut]
    total: int
    limit: int
    offset: int


class PublicationOut(BaseModel):
    nid: int
    title: str
    alias: str
    number: int | None
    period: str
    published: date
    excerpt: str


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    mode: Literal["citoyen", "editorial"] = "citoyen"
    thread_id: str | None = None

    @field_validator("question")
    @classmethod
    def strip_question(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("La question est vide.")
        return value

    @field_validator("thread_id")
    @classmethod
    def check_thread_id(cls, value: str | None) -> str | None:
        if value is not None and not THREAD_ID_PATTERN.match(value):
            raise ValueError("Identifiant de conversation invalide.")
        return value


class FeedbackRequest(BaseModel):
    trace_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    positive: bool
    comment: str = Field("", max_length=tracing.MAX_COMMENT_CHARS)


class FeedbackResponse(BaseModel):
    recorded: bool  # False si Langfuse est désactivé ou injoignable


class ReindexResponse(BaseModel):
    chunks: int




# ---------------------------------------------------------------- helpers

def _nodes():
    try:
        return store.all()
    except Exception:
        log.exception("Lecture des contenus Drupal impossible")
        raise HTTPException(503, DRUPAL_DOWN)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "inconnu"


def is_internal(request: Request) -> bool:
    """Requête de la console interne : jeton API_ADMIN_TOKEN présenté (comparaison à temps constant)."""
    sent = request.headers.get("authorization", "")
    return bool(ADMIN_TOKEN) and hmac.compare_digest(sent.encode(), f"Bearer {ADMIN_TOKEN}".encode())


def require_internal(request: Request) -> None:
    if not ADMIN_TOKEN:
        raise HTTPException(403, "Fonction interne désactivée sur ce serveur.")
    if not is_internal(request):
        raise HTTPException(401, "Jeton d'accès manquant ou invalide.")


def _teaser(t: content.Teaser) -> TeaserOut:
    return TeaserOut(**{**t.__dict__, "tags": list(t.tags)})


@lru_cache(maxsize=1)
def get_graph():
    return G.build_graph()


# ---------------------------------------------------------------- routes contenus

@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "langfuse": tracing.enabled()}


@app.get("/api/articles", response_model=Page)
def list_articles(limit: int = Query(10, ge=1, le=MAX_PAGE_SIZE), offset: int = Query(0, ge=0)) -> Page:
    items, total = content.latest_articles(_nodes(), limit, offset)
    return Page(items=[_teaser(t) for t in items], total=total, limit=limit, offset=offset)


@app.get("/api/alerts", response_model=list[TeaserOut])
def list_alerts() -> list[TeaserOut]:
    return [_teaser(t) for t in content.alerts(_nodes(), content.reference_date())]


@app.get("/api/events", response_model=EventPage)
def list_events(limit: int = Query(4, ge=1, le=MAX_PAGE_SIZE), offset: int = Query(0, ge=0)) -> EventPage:
    """Agenda : événements à venir ou en cours, du plus proche au plus lointain."""
    items, total = content.upcoming_events(_nodes(), content.reference_date(), limit, offset)
    return EventPage(items=[EventOut(**e.__dict__) for e in items], total=total, limit=limit, offset=offset)


@app.get("/api/publications", response_model=list[PublicationOut])
def list_publications(limit: int = Query(1, ge=1, le=MAX_PAGE_SIZE)) -> list[PublicationOut]:
    """Magazine municipal : derniers numéros parus."""
    return [PublicationOut(**p.__dict__) for p in content.latest_publications(_nodes(), limit)]


@app.get("/api/demarches", response_model=list[TeaserOut])
def list_demarches() -> list[TeaserOut]:
    return [_teaser(t) for t in content.demarches(_nodes())]


@app.get("/api/content", response_model=DetailOut)
def get_content(alias: str = Query(..., description="Chemin du contenu, ex. /actualites/plan-grand-froid")) -> DetailOut:
    if not ALIAS_PATTERN.match(alias):
        raise HTTPException(422, "Chemin invalide.")
    detail = content.find_by_alias(_nodes(), alias)
    if detail is None:
        raise HTTPException(404, "Contenu introuvable.")
    return DetailOut(**{**detail.__dict__, "tags": list(detail.tags)})


# ---------------------------------------------------------------- assistant

def _relative_links(answer: str) -> str:
    """Les agents citent les pages avec l'adresse publique du site : on rend les liens relatifs au front."""
    return answer.replace(config.SITE_URL.rstrip("/") + "/", "/")


SSE_DOC = {200: {"description": "Étapes du tour, puis la réponse : un événement SSE par étape (`event: <nom>`, "
                               "`data: <JSON>`). Modèle des données de chaque événement : " +
                               ", ".join(f"{name} = {model.__name__}" for name, model in SSE_EVENTS.items()) + ".",
                "content": {"text/event-stream": {"schema": {"oneOf": [
                    {"$ref": f"#/components/schemas/{model.__name__}"} for model in SSE_EVENTS.values()]}}}}}


@app.post("/api/chat", response_class=StreamingResponse, responses=SSE_DOC)
def chat(req: ChatRequest, request: Request) -> StreamingResponse:
    """Un tour de conversation, diffusé en SSE (voir server/chat_stream.py pour la liste des événements)."""
    internal = is_internal(request)
    if req.mode == "editorial" and not internal:
        raise HTTPException(403, "Le copilote éditorial est réservé à l'interface interne.")
    if not chat_limiter.allow(_client_ip(request)):
        raise HTTPException(429, "Trop de questions en peu de temps. Patientez une minute avant de recommencer.")
    if not llm_slots.acquire(blocking=False):
        raise HTTPException(429, "L'assistant répond déjà à beaucoup de questions. Réessayez dans quelques instants.")
    try:
        graph = get_graph()
    except Exception:
        llm_slots.release()
        log.exception("Construction du graphe impossible")
        raise HTTPException(503, chat_stream.ERROR_MESSAGE)
    thread_id = req.thread_id or uuid.uuid4().hex
    stream = chat_stream.stream_turn(
        graph, req.question, req.mode, thread_id, release=llm_slots.release, finalize=_relative_links,
        # Lien Langfuse et contenu des outils : console interne seulement
        trace_url=tracing.trace_url if internal else (lambda _: None), with_results=internal)
    return StreamingResponse(stream, media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/feedback", response_model=FeedbackResponse)
def feedback(req: FeedbackRequest, request: Request) -> FeedbackResponse:
    """Retour 👍 / 👎 sur une réponse, enregistré comme score sur sa trace Langfuse."""
    if not feedback_limiter.allow(_client_ip(request)):
        raise HTTPException(429, "Trop de retours en peu de temps.")
    return FeedbackResponse(recorded=tracing.record_feedback(req.trace_id, req.positive, req.comment.strip()))


# ---------------------------------------------------------------- description OpenAPI

def openapi_schema() -> dict:
    """Description OpenAPI de FastAPI, complétée par les modèles des événements SSE de /api/chat (un flux n'a pas
    de response_model) : les types TypeScript du site sont générés à partir de ce document."""
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
    _, defs = models_json_schema([(m, "serialization") for m in SSE_EVENTS.values()],
                                 ref_template="#/components/schemas/{model}")
    schema.setdefault("components", {}).setdefault("schemas", {}).update(defs.get("$defs", {}))
    app.openapi_schema = schema
    return schema


app.openapi = openapi_schema


# ---------------------------------------------------------------- routes internes

@app.post("/api/reindex", response_model=ReindexResponse, dependencies=[Depends(require_internal)])
def reindex() -> ReindexResponse:
    """Relit Drupal et reconstruit l'index des agents, après une modification dans le back-office."""
    try:
        chunks = tools.refresh()
    except Exception:
        log.exception("Réindexation impossible")
        raise HTTPException(503, DRUPAL_DOWN)
    store.invalidate()
    return ReindexResponse(chunks=chunks)


@app.get("/api/requests", response_model=list[Demande], dependencies=[Depends(require_internal)])
def list_requests(limit: int = Query(20, ge=1, le=MAX_REQUESTS_LISTED)) -> list[Demande]:
    """Demandes du CRM simulé, des plus récentes aux plus anciennes."""
    return sorted(tools.load_crm(), key=lambda d: d.cree_le, reverse=True)[:limit]
