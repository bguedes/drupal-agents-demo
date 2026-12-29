"""Arguments des outils : le contrat entre le LLM et chaque outil.

Ces schémas sont envoyés au LLM avec la description de l'outil : il connaît les valeurs et les formats acceptés avant
d'appeler. Un argument invalide est refusé avant l'exécution (message au modèle : server/tool_errors.py).
Une valeur vide ("") signifie « pas de filtre ». Types réutilisables : server/tool_types.py.
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from .tool_types import CategoryArg, ContentTypeArg, DateArg, EmailArg, RequestNumberArg, Text


# ---------------------------------------------------------------- agent Info

class SearchSiteArgs(BaseModel):
    """Recherche dans le texte des contenus du site."""
    query: Text = Field(min_length=2, description="Question ou mots-clés, en langage naturel.")
    content_type: ContentTypeArg = Field(default="all", description="Type de contenu ; \"all\" par défaut.")
    service: Text = Field(default="", description="Nom d'un service municipal, seulement si l'usager le demande.")
    updated_after: DateArg = Field(default="", description="Date AAAA-MM-JJ, ou vide.")


class QueryContentArgs(BaseModel):
    """Inventaire des contenus selon leurs métadonnées."""
    content_type: ContentTypeArg = Field(default="all", description="Type de contenu ; \"all\" par défaut.")
    service: str = Field(default="", description="Nom du service municipal, ou vide (pages démarches seulement).")
    tag: str = Field(default="", description="Mot-clé du contenu (ex. \"tarifs\", \"travaux\"), ou vide.")
    title_contains: str = Field(default="", description="Mot présent dans le titre, ou vide.")
    updated_before: DateArg = Field(default="", description="Date AAAA-MM-JJ, ou vide.")
    updated_after: DateArg = Field(default="", description="Date AAAA-MM-JJ, ou vide.")
    fields: str = Field(default="titre,url,mise_a_jour", description="Champs à renvoyer, séparés par des virgules.")


class AgendaArgs(BaseModel):
    """Recherche d'événements dans l'agenda."""
    start_date: DateArg = Field(default="", description="Date AAAA-MM-JJ ; vide = aujourd'hui.")
    end_date: DateArg = Field(default="", description="Date AAAA-MM-JJ ; vide = sans limite.")
    category: str = Field(default="", description="Mot de la catégorie ou du titre (ex. \"concert\").")


class OpeningHoursArgs(BaseModel):
    """Horaires d'un service municipal."""
    service: str = Field(min_length=2, description="Service municipal (mairie, piscine, médiathèque...).")
    day: DateArg = Field(default="", description=(
        "Jour demandé par l'usager (« demain », « samedi », « le 6 janvier »), AAAA-MM-JJ ; vide s'il n'en cite pas."))


# ---------------------------------------------------------------- agent Démarches

class CreateRequestArgs(BaseModel):
    """Création d'une demande dans le CRM."""
    category: CategoryArg = Field(description="Catégorie de la demande.")
    description: Text = Field(min_length=5, description="Description précise, avec le lieu pour un signalement.")
    citizen_name: Text = Field(min_length=2, description="Nom de l'usager.")
    citizen_email: EmailArg = Field(description="Adresse e-mail de l'usager.")


class RequestStatusArgs(BaseModel):
    """Suivi d'une demande existante."""
    request_number: RequestNumberArg = Field(description="Numéro de suivi, ex. VLM-2026-0001.")


# ---------------------------------------------------------------- copilote éditorial

class StaleContentArgs(BaseModel):
    """Recherche des contenus anciens."""
    months: int | None = Field(default=None, ge=1, le=120, description=(
        "Ancienneté minimale, en mois. Seulement si l'utilisateur donne une durée ; sinon, ne pas renseigner : "
        "le seuil de la politique éditoriale du site s'applique."))


class CompareSourcesArgs(BaseModel):
    """Comparaison de ce que le site dit sur un sujet."""
    topic: Text = Field(min_length=2, description="Sujet à comparer (ex. \"tarifs de la cantine\").")


class AuditPageArgs(BaseModel):
    """Audit éditorial d'une page."""
    page: Text = Field(min_length=1, description="URL, alias ou titre de la page.")
