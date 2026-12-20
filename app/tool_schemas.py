"""Schémas Pydantic des arguments des outils.

Ils sont envoyés au LLM avec la description de chaque outil (valeurs possibles, formats) : le modèle sait ce qui
est accepté avant d'appeler. Un argument invalide est refusé avant l'exécution de l'outil, et le modèle reçoit un
message clair en français (tool_argument_error) pour se corriger. Les validateurs « before » acceptent les
variantes courantes (« Actualités », « État civil ») avant la vérification stricte.
"""
from __future__ import annotations

from typing import Annotated, Literal

from langgraph.prebuilt.tool_node import ToolInvocationError
from pydantic import BaseModel, BeforeValidator, Field

from .schemas import EMAIL_PATTERN, REQUEST_NUMBER_PATTERN, CrmCategory, slug

DATE_OR_EMPTY = r"^(\d{4}-\d{2}-\d{2})?$"
ContentType = Literal["all", "page", "article", "faq", "evenement", "publication"]

CONTENT_TYPE_ALIASES = {
    "all": "all", "tout": "all", "tous": "all", "": "all",
    "page": "page", "pages": "page", "demarche": "page", "demarches": "page",
    "article": "article", "articles": "article", "actualite": "article", "actualites": "article",
    "faq": "faq", "evenement": "evenement", "evenements": "evenement", "agenda": "evenement",
    "publication": "publication", "publications": "publication", "magazine": "publication",
}


def _content_type(value: object) -> object:
    return CONTENT_TYPE_ALIASES.get(slug(value), value) if isinstance(value, str) else value


def _strip(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


def _slug(value: object) -> object:
    return slug(value) if isinstance(value, str) else value


def _upper(value: object) -> object:
    return value.strip().upper() if isinstance(value, str) else value


# Variantes acceptées avant la vérification stricte (« Actualités » -> "article", « État civil » -> "etat_civil")
ContentTypeArg = Annotated[ContentType, BeforeValidator(_content_type)]
Text = Annotated[str, BeforeValidator(_strip)]
CategoryArg = Annotated[CrmCategory, BeforeValidator(_slug)]


class SearchSiteArgs(BaseModel):
    query: Text = Field(min_length=2, description="Question ou mots-clés, en langage naturel.")
    content_type: ContentTypeArg = Field("all", description="Type de contenu ; \"all\" par défaut.")
    service: Text = Field("", description="Nom d'un service municipal, seulement si l'usager le demande.")
    updated_after: Text = Field("", pattern=DATE_OR_EMPTY, description="Date AAAA-MM-JJ, ou vide.")


class QueryContentArgs(BaseModel):
    content_type: ContentTypeArg = Field("all", description="Type de contenu ; \"all\" par défaut.")
    service: str = ""
    tag: str = ""
    title_contains: str = ""
    updated_before: Text = Field("", pattern=DATE_OR_EMPTY, description="Date AAAA-MM-JJ, ou vide.")
    updated_after: Text = Field("", pattern=DATE_OR_EMPTY, description="Date AAAA-MM-JJ, ou vide.")
    fields: str = Field("titre,url,mise_a_jour", description="Champs à renvoyer, séparés par des virgules.")


class AgendaArgs(BaseModel):
    start_date: Text = Field("", pattern=DATE_OR_EMPTY, description="Date AAAA-MM-JJ ; vide = aujourd'hui.")
    end_date: Text = Field("", pattern=DATE_OR_EMPTY, description="Date AAAA-MM-JJ ; vide = sans limite.")
    category: str = Field("", description="Mot de la catégorie ou du titre (ex. \"concert\").")


class OpeningHoursArgs(BaseModel):
    service: str = Field(min_length=2, description="Service municipal (mairie, piscine, médiathèque...).")


class CreateRequestArgs(BaseModel):
    category: CategoryArg = Field(description="Catégorie de la demande.")
    description: Text = Field(min_length=5, description="Description précise, avec le lieu pour un signalement.")
    citizen_name: Text = Field(min_length=2, description="Nom de l'usager.")
    citizen_email: Text = Field(pattern=EMAIL_PATTERN, description="Adresse e-mail de l'usager.")


class RequestStatusArgs(BaseModel):
    request_number: Annotated[str, BeforeValidator(_upper)] = Field(
        pattern=REQUEST_NUMBER_PATTERN, description="Numéro de suivi, ex. VLM-2026-0001.")


class StaleContentArgs(BaseModel):
    months: int | None = Field(None, ge=1, le=120, description=(
        "Ancienneté minimale, en mois. Seulement si l'utilisateur donne une durée ; sinon, ne pas renseigner : "
        "le seuil de la politique éditoriale du site s'applique."))


class CompareSourcesArgs(BaseModel):
    topic: Text = Field(min_length=2, description="Sujet à comparer (ex. \"tarifs de la cantine\").")


class AuditPageArgs(BaseModel):
    page: Text = Field(min_length=1, description="URL, alias ou titre de la page.")


# ---------------------------------------------------------------- message d'erreur renvoyé au modèle

FORMAT_HINTS = {
    DATE_OR_EMPTY: "une date au format AAAA-MM-JJ, ou une valeur vide",
    EMAIL_PATTERN: "une adresse e-mail valide (demandez-la à l'usager)",
    REQUEST_NUMBER_PATTERN: "un numéro de la forme VLM-2026-0001",
}


def _explain(error: dict) -> str:
    field = ".".join(str(part) for part in error.get("loc", ())) or "arguments"
    kind, ctx = error.get("type", ""), error.get("ctx", {})
    if kind == "literal_error":
        expected = str(ctx.get("expected", "")).replace(" or ", " ou ")  # message Pydantic en anglais
        return f"{field} : valeur non autorisée, choisir parmi {expected}"
    if kind == "string_pattern_mismatch":
        hint = FORMAT_HINTS.get(ctx.get("pattern"), "voir la description de l'outil")
        return f"{field} : format attendu, {hint}"
    if kind == "string_too_short":
        return f"{field} : valeur vide ou trop courte"
    if kind == "missing":
        return f"{field} : argument obligatoire manquant"
    if kind.startswith(("int_", "greater", "less")):
        return f"{field} : nombre invalide ou hors limites"
    return f"{field} : valeur invalide"


def tool_argument_error(error: ToolInvocationError) -> str:
    """Message renvoyé au modèle quand ses arguments sont refusés : il peut corriger et rappeler l'outil.
    L'annotation limite ce gestionnaire aux erreurs d'arguments : les autres erreurs remontent normalement."""
    details = "\n".join(f"- {_explain(e)}" for e in error.source.errors())
    return f"Arguments refusés pour l'outil {error.tool_name} :\n{details}\nCorrigez les arguments et rappelez l'outil."

