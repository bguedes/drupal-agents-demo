"""Outils donnés à chaque agent : au plus quatre, un petit modèle choisit mal au-delà.

Les arguments de chaque outil sont décrits et validés par un schéma Pydantic (server/tools/schemas.py)."""
from __future__ import annotations

from .crm import create_request, get_request_status
from .editorial import audit_page, compare_sources, list_stale_content
from .practical import get_agenda, get_opening_hours
from .search import query_content, search_site

CITIZEN_INFO_TOOLS = [search_site, get_opening_hours, get_agenda, query_content]
DEMARCHES_TOOLS = [search_site, create_request, get_request_status]
EDITORIAL_TOOLS = [list_stale_content, compare_sources, audit_page, query_content]
