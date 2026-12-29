"""Lecture des contenus Drupal via JSON:API (module core de Drupal 8+).

Deux sources possibles, avec le même format :
  - un Drupal 10/11 (DRUPAL_BASE_URL, par exemple http://localhost:8081) : GET /jsonapi/node/{bundle}
  - les fichiers d'export locaux data/jsonapi/node--{bundle}.json (par défaut)
"""
from __future__ import annotations

import html
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date

import httpx

from ..core import config

log = logging.getLogger("valmont.drupal")


@dataclass
class Node:
    nid: int
    uuid: str
    bundle: str
    title: str
    url: str
    changed: date
    body_html: str
    tags: list[str] = field(default_factory=list)
    service: str = ""
    horaires: str = ""
    meta_description: str | None = None  # None = champ absent du type de contenu
    alias: str = ""  # chemin relatif (ex. /actualites/plan-grand-froid), utilisé par le front
    # Type « evenement »
    date_start: date | None = None
    date_end: date | None = None
    place: str = ""
    category: str = ""
    # Type « publication »
    issue_number: int | None = None
    period: str = ""
    published: date | None = None

    @property
    def text(self) -> str:
        return html_to_text(self.body_html)


def html_to_text(value: str) -> str:
    value = re.sub(r"<h[1-6][^>]*>(.*?)</h[1-6]>", r"\n## \1\n", value, flags=re.S)
    value = re.sub(r"</p>|<br\s*/?>", "\n", value)
    value = re.sub(r"<[^>]+>", "", value)
    value = html.unescape(value)
    return re.sub(r"\n{2,}", "\n", value).strip()


def _date(value) -> date | None:
    """Champ date Drupal « date seule » (AAAA-MM-JJ) ; tolère une date-heure ISO et les valeurs vides."""
    if isinstance(value, dict):  # champ date-plage éventuel : {"value": ..., "end_value": ...}
        value = value.get("value")
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        log.warning("Date Drupal illisible : %r", value)
        return None


def _int(value) -> int | None:
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _parse(item: dict) -> Node:
    a = item["attributes"]
    bundle = item["type"].split("--", 1)[1]
    alias = (a.get("path") or {}).get("alias") or f"/node/{a['drupal_internal__nid']}"
    return Node(
        nid=a["drupal_internal__nid"],
        uuid=item["id"],
        bundle=bundle,
        title=a["title"],
        url=config.SITE_URL + alias,
        changed=date.fromisoformat(a["changed"][:10]),
        body_html=(a.get("body") or {}).get("value", ""),
        tags=a.get("field_tags") or [],
        service=a.get("field_service") or "",
        horaires=a.get("field_horaires") or "",
        # champ présent mais vide (null dans un vrai Drupal) -> "" ; champ absent du type de contenu -> None
        meta_description=(a.get("field_meta_description") or "") if "field_meta_description" in a else None,
        alias=alias,
        date_start=_date(a.get("field_date_debut")),
        date_end=_date(a.get("field_date_fin")),
        place=a.get("field_lieu") or "",
        category=a.get("field_categorie") or "",
        issue_number=_int(a.get("field_numero")),
        period=a.get("field_periode") or "",
        published=_date(a.get("field_date_parution")),
    )


def resolve_tags(doc: dict) -> list[dict]:
    """Dans un vrai Drupal, les étiquettes sont des termes de taxonomie : JSON:API les renvoie en
    « relationships », et leurs noms dans « included » (avec ?include=field_tags). On les ramène en liste
    de noms dans attributes.field_tags, le format des fichiers d'export de la démo."""
    names = {inc["id"]: inc.get("attributes", {}).get("name", "")
             for inc in doc.get("included", []) if inc.get("type", "").startswith("taxonomy_term--")}
    for item in doc.get("data", []):
        rel = (item.get("relationships") or {}).get("field_tags", {}).get("data")
        if isinstance(rel, list):
            item["attributes"]["field_tags"] = [names[r["id"]] for r in rel if r.get("id") in names]
    return doc.get("data", [])


def _fetch_http(bundle: str) -> list[dict]:
    base = f"{config.DRUPAL_BASE_URL.rstrip('/')}/jsonapi/node/{bundle}?filter[status]=1"
    headers = {"Accept": "application/vnd.api+json"}
    items = []
    with httpx.Client(timeout=10) as client:
        resp = client.get(base + "&include=field_tags", headers=headers)
        if resp.status_code == 400:  # type de contenu sans champ field_tags : on relit sans « include »
            resp = client.get(base, headers=headers)
        if resp.status_code == 404:  # type pas encore créé dans ce Drupal (installation antérieure) : on l'ignore
            log.warning("Type de contenu absent de Drupal : %s", bundle)
            return []
        while True:  # pagination JSON:API (links.next)
            doc = resp.raise_for_status().json()
            items.extend(resolve_tags(doc))
            nxt = (doc.get("links", {}).get("next") or {}).get("href")
            if not nxt:
                return items
            resp = client.get(nxt, headers=headers)


def _fetch_file(bundle: str) -> list[dict]:
    path = config.JSONAPI_DIR / f"node--{bundle}.json"
    return json.loads(path.read_text(encoding="utf-8"))["data"] if path.exists() else []


def load_nodes() -> list[Node]:
    fetch = _fetch_http if config.DRUPAL_BASE_URL else _fetch_file
    nodes = []
    for bundle in config.DRUPAL_BUNDLES:
        nodes.extend(_parse(item) for item in fetch(bundle) if item["attributes"].get("status", True))
    return nodes
