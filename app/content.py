"""Service de contenus du site : lecture des nœuds Drupal, mise en cache et règles d'affichage.

Utilisé par l'API (front React) et réutilisable par les agents : une seule source de vérité
pour « quelles sont les actualités », « quelles alertes afficher », « quelle page pour cet alias ».
Les fonctions de sélection sont pures (elles prennent les nœuds et la date en paramètre) pour être testables.
"""
from __future__ import annotations

import logging
import os
import threading
import time
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from .drupal_client import Node, html_to_text, load_nodes

log = logging.getLogger("valmont.content")

CACHE_TTL_SECONDS = 60
EXCERPT_CHARS = 180
ALERT_WINDOW_DAYS = 30
ALERT_TAGS = frozenset({"travaux", "eau", "piscine", "hiver", "coupure", "fermeture"})
DEMARCHE_PREFIXES = ("/demarches/", "/education/", "/solidarite/", "/cadre-de-vie/")

# Étiquettes Drupal -> rubrique affichée sur les cartes (la première étiquette reconnue l'emporte)
CATEGORY_BY_TAG: dict[str, str] = {
    "travaux": "Travaux",
    "eau": "Travaux",
    "voirie": "Travaux",
    "budget participatif": "Démocratie locale",
    "démocratie locale": "Démocratie locale",
    "recensement": "Vie municipale",
    "conseil municipal": "Vie municipale",
    "solidarité": "Solidarité",
    "ccas": "Solidarité",
    "seniors": "Solidarité",
    "loisirs": "Enfance",
    "école": "Enfance",
    "cantine": "Enfance",
    "stationnement": "Stationnement",
    "vélo": "Mobilités",
    "mobilité": "Mobilités",
    "déchets": "Cadre de vie",
    "encombrants": "Cadre de vie",
    "événement": "Sortir",
    "noël": "Sortir",
    "piscine": "Sport",
}
DEFAULT_CATEGORY = "Actualité"


def _norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.lower().strip())
    return "".join(c for c in value if not unicodedata.combining(c))


_CATEGORY_NORM = {_norm(k): v for k, v in CATEGORY_BY_TAG.items()}
_ALERT_NORM = frozenset(_norm(t) for t in ALERT_TAGS)


@dataclass(frozen=True)
class Teaser:
    nid: int
    bundle: str
    title: str
    alias: str
    changed: date
    category: str
    excerpt: str
    tags: tuple[str, ...]


@dataclass(frozen=True)
class Detail:
    nid: int
    bundle: str
    title: str
    alias: str
    changed: date
    category: str
    body_html: str
    tags: tuple[str, ...]
    service: str
    horaires: str
    meta_description: str
    # Champs propres aux événements et aux publications (vides pour les autres types)
    date_start: date | None = None
    date_end: date | None = None
    place: str = ""
    issue_number: int | None = None
    period: str = ""
    published: date | None = None


@dataclass(frozen=True)
class EventTeaser:
    nid: int
    title: str
    alias: str
    category: str
    excerpt: str
    date_start: date
    date_end: date | None
    place: str


@dataclass(frozen=True)
class PublicationTeaser:
    nid: int
    title: str
    alias: str
    number: int | None
    period: str
    published: date
    excerpt: str


# ---------------------------------------------------------------- règles pures

def reference_date() -> date:
    """Date du jour, recalculée à chaque appel (un serveur reste lancé plusieurs jours) ; TODAY la fige pour les démos."""
    override = os.getenv("TODAY")
    return date.fromisoformat(override) if override else date.today()


def category_for(tags: Sequence[str]) -> str:
    for tag in tags:
        label = _CATEGORY_NORM.get(_norm(tag))
        if label:
            return label
    return DEFAULT_CATEGORY


def excerpt(node: Node, max_chars: int = EXCERPT_CHARS) -> str:
    """Résumé de carte : la meta description si elle existe, sinon le début du texte, coupé sur un mot."""
    if node.meta_description:
        return node.meta_description
    text = " ".join(html_to_text(node.body_html).replace("## ", "").split())
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars].rsplit(" ", 1)[0].rstrip(",;:")
    return f"{cut}…"


def to_teaser(node: Node) -> Teaser:
    return Teaser(nid=node.nid, bundle=node.bundle, title=node.title, alias=node.alias, changed=node.changed,
                  category=category_for(node.tags), excerpt=excerpt(node), tags=tuple(node.tags))


def _category(node: Node) -> str:
    """Catégorie saisie dans Drupal (événements), sinon déduite des étiquettes."""
    return node.category or category_for(node.tags)


def to_detail(node: Node) -> Detail:
    return Detail(nid=node.nid, bundle=node.bundle, title=node.title, alias=node.alias, changed=node.changed,
                  category=_category(node), body_html=node.body_html, tags=tuple(node.tags),
                  service=node.service, horaires=node.horaires, meta_description=node.meta_description or "",
                  date_start=node.date_start, date_end=node.date_end, place=node.place,
                  issue_number=node.issue_number, period=node.period, published=node.published)


def to_event(node: Node) -> EventTeaser:
    return EventTeaser(nid=node.nid, title=node.title, alias=node.alias, category=_category(node),
                       excerpt=excerpt(node), date_start=node.date_start, date_end=node.date_end, place=node.place)


def to_publication(node: Node) -> PublicationTeaser:
    return PublicationTeaser(nid=node.nid, title=node.title, alias=node.alias, number=node.issue_number,
                             period=node.period, published=node.published or node.changed, excerpt=excerpt(node))


def latest_articles(nodes: Sequence[Node], limit: int, offset: int = 0) -> tuple[list[Teaser], int]:
    """Actualités de la plus récente à la plus ancienne ; renvoie aussi le total pour la pagination."""
    articles = sorted((n for n in nodes if n.bundle == "article"), key=lambda n: (n.changed, n.nid), reverse=True)
    return [to_teaser(n) for n in articles[offset:offset + limit]], len(articles)


def alerts(nodes: Sequence[Node], today: date, window_days: int = ALERT_WINDOW_DAYS, limit: int = 3) -> list[Teaser]:
    """Flash info : actualités récentes portant une étiquette d'alerte (travaux, coupure, fermeture…)."""
    since = today - timedelta(days=window_days)
    hits = [n for n in nodes
            if n.bundle == "article" and since <= n.changed <= today
            and any(_norm(t) in _ALERT_NORM for t in n.tags)]
    hits.sort(key=lambda n: n.changed, reverse=True)
    return [to_teaser(n) for n in hits[:limit]]


def events_between(nodes: Sequence[Node], start: date, end: date | None = None) -> list[Node]:
    """Événements en cours ou à venir entre deux dates (incluses), du plus proche au plus lointain.

    Un événement sur plusieurs jours reste affiché jusqu'à sa date de fin ; sans date de début, il est ignoré.
    """
    hits = [n for n in nodes
            if n.bundle == "evenement" and n.date_start is not None
            and (n.date_end or n.date_start) >= start
            and (end is None or n.date_start <= end)]
    return sorted(hits, key=lambda n: (n.date_start, n.nid))


def upcoming_events(nodes: Sequence[Node], today: date, limit: int, offset: int = 0) -> tuple[list[EventTeaser], int]:
    """Agenda : événements à venir (ou en cours), avec le total pour la pagination."""
    events = events_between(nodes, today)
    return [to_event(n) for n in events[offset:offset + limit]], len(events)


def latest_publications(nodes: Sequence[Node], limit: int) -> list[PublicationTeaser]:
    """Publications (magazine municipal), de la plus récente à la plus ancienne."""
    pubs = sorted((n for n in nodes if n.bundle == "publication"),
                  key=lambda n: (n.published or n.changed, n.nid), reverse=True)
    return [to_publication(n) for n in pubs[:limit]]


def demarches(nodes: Sequence[Node]) -> list[Teaser]:
    pages = [n for n in nodes if n.bundle == "page" and n.alias.startswith(DEMARCHE_PREFIXES)]
    return [to_teaser(n) for n in sorted(pages, key=lambda n: _norm(n.title))]


def find_by_alias(nodes: Sequence[Node], alias: str) -> Detail | None:
    wanted = "/" + alias.strip().strip("/")
    for n in nodes:
        if n.alias.rstrip("/") == wanted:
            return to_detail(n)
    return None


# ---------------------------------------------------------------- dépôt avec cache

class NodeStore:
    """Charge les nœuds Drupal et les garde en mémoire CACHE_TTL_SECONDS secondes.

    - Un seul rafraîchissement à la fois : pendant qu'il tourne, les autres requêtes reçoivent la version en cache
      (sans attendre Drupal), sauf au tout premier chargement.
    - Si Drupal est injoignable, on sert la dernière version connue et on ne réessaie qu'après RETRY_SECONDS.
    """

    RETRY_SECONDS = 15.0

    def __init__(self, loader: Callable[[], list[Node]] = load_nodes, ttl: float = CACHE_TTL_SECONDS,
                 clock: Callable[[], float] = time.monotonic, retry: float = RETRY_SECONDS):
        self._loader, self._ttl, self._clock, self._retry = loader, ttl, clock, retry
        self._nodes: tuple[Node, ...] = ()
        self._next_refresh: float | None = None  # None = jamais chargé
        self._refresh_lock = threading.Lock()

    def invalidate(self) -> None:
        """Force une relecture de Drupal à la prochaine demande (après une réindexation)."""
        if self._next_refresh is not None:
            self._next_refresh = self._clock() - 1

    def all(self) -> tuple[Node, ...]:
        if self._next_refresh is not None and self._clock() < self._next_refresh:
            return self._nodes
        first_load = self._next_refresh is None
        # Premier chargement : tout le monde attend. Ensuite : un seul rafraîchit, les autres servent le cache.
        if not self._refresh_lock.acquire(blocking=first_load):
            return self._nodes
        try:
            if self._next_refresh is not None and self._clock() < self._next_refresh:
                return self._nodes  # rafraîchi par un autre thread pendant l'attente
            try:
                self._nodes = tuple(self._loader())
                self._next_refresh = self._clock() + self._ttl
            except Exception:
                if self._next_refresh is None:  # rien en cache : l'erreur remonte
                    raise
                log.warning("Drupal injoignable : contenus servis depuis le cache", exc_info=True)
                self._next_refresh = self._clock() + self._retry
            return self._nodes
        finally:
            self._refresh_lock.release()
