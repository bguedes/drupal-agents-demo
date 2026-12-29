"""Actualités plus récentes sur le même sujet qu'une page trouvée (garde-fou `actualite_plus_recente`)."""
from __future__ import annotations

from ..knowledge.drupal_client import Node
from ..knowledge.nodes import all_nodes, plain

RELATED_MIN_TAGS = 2   # étiquettes communes pour qu'une actualité porte sur le même sujet qu'une page
RELATED_TEXT_CHARS = 900
MAX_NEWER_NEWS = 2     # au plus, dans l'ordre des pages trouvées : ne pas noyer les résultats


def tags_of(n: Node) -> set[str]:
    return {plain(t) for t in n.tags}


def newer_news(hits: list[dict]) -> list[tuple[str, Node]]:
    """Actualités plus récentes qu'une page trouvée et sur le même sujet (au moins RELATED_MIN_TAGS étiquettes de
    taxonomie communes), absentes des résultats : (url de la page, actualité). Une page de démarche n'est pas
    toujours mise à jour quand une actualité annonce un changement (nouveaux tarifs...) ; sans ce complément, la
    recherche vectorielle peut classer la page, longue et détaillée, loin devant l'actualité, courte."""
    nodes = {n.url: n for n in all_nodes()}
    seen = {h["url"] for h in hits}
    found = []
    for h in hits:
        page = nodes.get(h["url"])
        if h["bundle"] != "page" or page is None:
            continue
        for n in all_nodes():
            if (n.bundle == "article" and n.url not in seen and n.changed > page.changed
                    and len(tags_of(n) & tags_of(page)) >= RELATED_MIN_TAGS):
                seen.add(n.url)
                found.append((page.url, n))
    return found[:MAX_NEWER_NEWS]


def format_news(n: Node) -> str:
    return (f"[Actualité plus récente sur le même sujet | mise à jour le {n.changed.isoformat()} | {n.url}]\n"
            f"{n.title}\n{n.text[:RELATED_TEXT_CHARS]}")
