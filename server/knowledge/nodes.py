"""Contenus du site gardés en mémoire pour les outils des agents, et recherche d'un contenu par sa référence."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from ..core import config
from . import index
from .drupal_client import Node, load_nodes


@lru_cache
def all_nodes() -> tuple[Node, ...]:
    return tuple(load_nodes())


def refresh() -> int:
    """Relit les contenus Drupal et reconstruit l'index : à appeler après une modification dans le back-office
    (sinon les outils qui lisent les métadonnées gardent l'ancienne liste en cache). Renvoie le nombre d'extraits."""
    all_nodes.cache_clear()
    return index.build_index()


def plain(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def find_node(ref: str) -> Node | None:
    """Retrouve un contenu par URL, alias, nid ou titre approché."""
    ref_n = plain(ref.strip())
    for n in all_nodes():
        if ref_n in (plain(n.url), plain(n.url.replace(config.SITE_URL, "")), str(n.nid)):
            return n
    words = set(re.findall(r"\w{3,}", ref_n))
    best, best_score = None, 0
    for n in all_nodes():
        score = len(words & set(re.findall(r"\w{3,}", plain(n.title))))
        if score > best_score:
            best, best_score = n, score
    return best
