"""Types réutilisables des arguments d'outils : format attendu et normalisation.

Chaque type accepte les variantes courantes (« Actualités », « État civil », espaces en trop) avant la vérification
stricte. Les schémas de server/tools/schemas.py n'ont plus qu'à les nommer.
"""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BeforeValidator, Field

from ..core.schemas import EMAIL_PATTERN, REQUEST_NUMBER_PATTERN, CrmCategory, slug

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


# Field avant BeforeValidator : dans l'autre ordre, le format disparaît du schéma envoyé au modèle
Text = Annotated[str, BeforeValidator(_strip)]  # sans espaces autour
DateArg = Annotated[str, Field(pattern=DATE_OR_EMPTY), BeforeValidator(_strip)]  # AAAA-MM-JJ, ou vide
EmailArg = Annotated[str, Field(pattern=EMAIL_PATTERN), BeforeValidator(_strip)]
RequestNumberArg = Annotated[str, Field(pattern=REQUEST_NUMBER_PATTERN), BeforeValidator(_upper)]  # VLM-2026-0001
ContentTypeArg = Annotated[ContentType, BeforeValidator(_content_type)]  # « Actualités » -> "article"
CategoryArg = Annotated[CrmCategory, BeforeValidator(_slug)]  # « État civil » -> "etat_civil"
