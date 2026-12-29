"""Requêtes et réponses de l'API : le contrat entre server/api/app.py et ses clients (site React, module Drupal).

Publiés dans /openapi.json, d'où sont générés les types TypeScript du site : après une modification, lancer
python scripts/export_openapi.py. Les événements SSE du chat et la demande du CRM sont dans server/core/schemas.py.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..core.tracing import MAX_COMMENT_CHARS

MAX_QUESTION_CHARS = 1000
# Identifiants de conversation générés par le serveur (uuid4 hex) : impossibles à deviner, donc à partager par erreur
THREAD_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")


# ---------------------------------------------------------------- contenus du site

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


# ---------------------------------------------------------------- assistant et retours usager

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
    comment: str = Field("", max_length=MAX_COMMENT_CHARS)


class FeedbackResponse(BaseModel):
    recorded: bool  # False si Langfuse est désactivé ou injoignable


# ---------------------------------------------------------------- routes internes

class ReindexResponse(BaseModel):
    chunks: int
