"""Indexation vectorielle des contenus Drupal : découpage, embeddings du serveur de modèles, stockage dans
PostgreSQL + pgvector (server/knowledge/vector_store.py), recherche filtrée par les métadonnées Drupal."""
from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from functools import lru_cache

from datetime import date

from ..core import config
from ..core.fr_dates import date_span, long_date
from .drupal_client import Node, load_nodes
from .vector_store import Chunk, Filters, make_store

INDEX_VERSION = "v4"  # à incrémenter quand les métadonnées indexées changent (force la reconstruction)
TYPE_LABELS = {"page": "Page démarche", "article": "Actualité", "faq": "FAQ",
               "evenement": "Événement", "publication": "Publication"}


class _FakeEmbeddings:
    """Embeddings déterministes par hachage de mots, pour tester sans serveur de modèles (EMBED_MODEL=fake)."""

    dim = 256

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for w in re.findall(r"\w+", text.lower()):
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % self.dim] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def embed_documents(self, texts):
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        return self._vec(text)


@lru_cache
def embeddings():
    if config.EMBED_MODEL == "fake":
        return _FakeEmbeddings()
    from ..core.llm import embedding_model
    return embedding_model()


def chunk_node(node: Node) -> list[str]:
    """Un chunk par section (titre H2), préfixé du titre de la page pour garder le contexte."""
    sections = re.split(r"\n(?=## )", node.text)
    chunks = []
    for s in sections:
        s = s.strip()
        if s:
            chunks.append(f"{node.title}\n{s}")
    if node.horaires:
        chunks.append(f"{node.title}\nHoraires ({node.service}) : {node.horaires}")
    if node.date_start:  # événement : date et lieu en clair, pour répondre à « quand ? » et « où ? »
        place = f", {node.place}" if node.place else ""
        chunks.append(f"{node.title}\nÉvénement ({node.category or 'agenda'}) {date_span(node.date_start, node.date_end)}{place}.")
    if node.issue_number is not None:
        parution = f", paru le {long_date(node.published, with_weekday=False)}" if node.published else ""
        chunks.append(f"{node.title}\nMagazine municipal n°{node.issue_number} ({node.period}){parution}.")
    return chunks


def _index_key() -> str:
    return f"{INDEX_VERSION}:{config.EMBED_MODEL}"


def norm(s: str) -> str:
    """Minuscules sans accents, pour comparer des libellés (« État civil » == « etat civil »)."""
    s = unicodedata.normalize("NFKD", s.lower().strip())
    return "".join(c for c in s if not unicodedata.combining(c))


@lru_cache
def store():
    """PostgreSQL + pgvector si VECTOR_DB_URL est renseignée, sinon un index en mémoire du processus."""
    return make_store(config.VECTOR_DB_URL)


def build_index() -> int:
    nodes = load_nodes()
    pieces = [(n, i, text) for n in nodes for i, text in enumerate(chunk_node(n))]
    vectors = embeddings().embed_documents([text for _, _, text in pieces])
    chunks = [Chunk(id=f"{n.nid}-{i}", text=text, embedding=list(vec), nid=n.nid, title=n.title, url=n.url,
                    bundle=n.bundle, service=norm(n.service), changed=n.changed)
              for (n, i, text), vec in zip(pieces, vectors)]
    store().replace(chunks, _index_key())
    return len(chunks)


def search(query: str, k: int = 5, bundle: str | None = None, service: str | None = None,
           updated_after: str | None = None) -> list[dict]:
    """Recherche sémantique, avec filtres optionnels sur les métadonnées Drupal :
    type de contenu (bundle), service, date de mise à jour minimale (AAAA-MM-JJ)."""
    # index absent, ou construit avec un autre modèle d'embeddings ou d'anciennes métadonnées : on reconstruit
    if store().stored_key() != _index_key():
        build_index()
    filters = Filters(bundle=bundle or None, service=norm(service) if service else None,  # sans service : inclus
                      updated_after=date.fromisoformat(updated_after[:10]) if updated_after else None)
    return store().query(embeddings().embed_query(query), k, filters)


def wait_for_drupal(timeout: int) -> None:
    """Attend que l'API JSON:API de Drupal réponde (premier démarrage : installation en cours)."""
    import time

    import httpx
    url = f"{config.DRUPAL_BASE_URL.rstrip('/')}/jsonapi/node/page?page[limit]=1"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if httpx.get(url, timeout=5).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        print(f"En attente de Drupal ({url})...", flush=True)
        time.sleep(10)
    raise TimeoutError(f"Drupal ne répond pas après {timeout} s")


def main(argv: list[str]) -> int:
    """Indexation au démarrage : une panne de Drupal ou du serveur de modèles donne un message clair, sans trace."""
    import httpx
    from openai import APIConnectionError
    try:
        if "--wait" in argv and config.DRUPAL_BASE_URL:
            wait_for_drupal(int(argv[argv.index("--wait") + 1]))
        count = build_index()
    except APIConnectionError:
        problem = (f"Serveur de modèles injoignable sur {config.LLM_BASE_URL} : "
                   "démarrez LM Studio (Developer > Start Server, ou lms server start).")
    except (TimeoutError, httpx.HTTPError) as exc:
        problem = f"Drupal injoignable sur {config.DRUPAL_BASE_URL} : {exc}"
    else:
        where = "PostgreSQL (pgvector)" if config.VECTOR_DB_URL else "la mémoire du processus"
        print(f"{count} extraits indexés dans {where}")
        return 0
    # search() ne reconstruit l'index que s'il est absent ou périmé (modèle ou métadonnées)
    if store().stored_key() == _index_key():
        outcome = "L'index précédent est conservé. Pour prendre en compte les contenus modifiés : ./run.sh reindex"
    else:
        outcome = "L'index sera construit à la première question."
    print(f"Indexation non faite. {problem}\n{outcome}", flush=True)
    return 1


if __name__ == "__main__":
    import sys
    sys.exit(main(sys.argv[1:]))
