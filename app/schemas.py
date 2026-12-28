"""Formats d'échange de la démo, validés par Pydantic : une seule définition pour le code, le LLM et le front.

- RouteDecision : sortie structurée du routeur (le schéma est envoyé au serveur de modèles, qui contraint sa sortie) ;
- Demande : une demande du CRM simulé (fichier JSON relu et réécrit par les outils) ;
- événements SSE de POST /api/chat : publiés dans /openapi.json, d'où sont générés les types TypeScript du site.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Route = Literal["info", "demarche", "hors_sujet"]
Mode = Literal["citoyen", "editorial"]

CRM_CATEGORIES = ("voirie", "proprete", "encombrants", "etat_civil", "education", "urbanisme", "autre")
CrmCategory = Literal["voirie", "proprete", "encombrants", "etat_civil", "education", "urbanisme", "autre"]

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$"
REQUEST_NUMBER_PATTERN = r"^VLM-\d{4}-\d{4}$"


def slug(value: str) -> str:
    """« État civil » -> « etat_civil » : minuscules, sans accents, mots reliés par « _ »."""
    plain = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower().strip()
    return re.sub(r"[\s\-]+", "_", plain)


class RouteDecision(BaseModel):
    """Réponse attendue du routeur."""
    model_config = ConfigDict(extra="forbid")  # additionalProperties: false, exigé par les schémas stricts

    route: Route = Field(description="Catégorie de la dernière demande de l'usager.")


class Demande(BaseModel):
    """Une demande citoyenne du CRM simulé."""
    numero: str = Field(pattern=REQUEST_NUMBER_PATTERN)
    categorie: CrmCategory
    description: str = Field(min_length=1)
    nom: str = Field(min_length=1)
    email: str = Field(pattern=EMAIL_PATTERN)
    statut: str = Field(min_length=1)
    cree_le: datetime
    delai_cible: str

    @field_validator("categorie", mode="before")
    @classmethod
    def normalize_category(cls, value: object) -> object:
        return slug(value) if isinstance(value, str) else value


# ---------------------------------------------------------------- événements SSE de POST /api/chat

class StartEvent(BaseModel):
    """Début du tour."""
    thread_id: str
    mode: Mode


class RouteEvent(BaseModel):
    """Décision du routeur."""
    node: str
    route: Route


class ToolCallEvent(BaseModel):
    """Un agent appelle un outil."""
    node: str
    name: str
    args: dict[str, object]


class ToolResultEvent(BaseModel):
    """Résultat d'un outil. `content` (tronqué) n'est envoyé qu'à la console interne."""
    node: str
    name: str
    content: str | None = None


class GuardrailEvent(BaseModel):
    """Garde-fou du harness déclenché. `details` : explication, ou liste des liens ou filtres retirés, ou des actualités ajoutées."""
    node: str
    name: Literal["recherche_de_repli", "liens_retires", "routage_de_secours", "email_non_fourni", "filtre_non_demande",
                  "actualite_plus_recente", "appel_outil_repare",
                  "donnee_non_sourcee", "telephone_corrige", "date_corrigee", "bloc_outil_retire",
                  "lien_repare"]
    details: str | list[str]


class AnswerEvent(BaseModel):
    """Réponse finale. `trace_url` n'est renseigné que pour la console interne."""
    answer: str
    thread_id: str
    trace_id: str | None
    trace_url: str | None


class ErrorEvent(BaseModel):
    """Échec du tour (message générique, le détail est dans les journaux du serveur)."""
    message: str


SSE_EVENTS: dict[str, type[BaseModel]] = {
    "start": StartEvent, "route": RouteEvent, "tool_call": ToolCallEvent, "tool_result": ToolResultEvent,
    "guardrail": GuardrailEvent, "answer": AnswerEvent, "error": ErrorEvent,
}
