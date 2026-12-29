"""Stockage des extraits vectorisés : PostgreSQL + pgvector (démo), ou en mémoire (tests, lancement sans base).

Les deux implémentations ont la même interface (replace, query, stored_key) : server/knowledge/index.py ne sait pas laquelle
il utilise. PostgreSQL est choisi quand VECTOR_DB_URL est renseignée (docker-compose.yml le fait pour l'API).

Recherche exacte (parcours de tous les extraits, distance cosinus) : à quelques centaines d'extraits, c'est plus
rapide et plus juste qu'un index approché HNSW, qui peut perdre des résultats quand on filtre. Au-delà de quelques
dizaines de milliers d'extraits, on ajouterait CREATE INDEX ... USING hnsw (embedding vector_cosine_ops) avec
SET hnsw.iterative_scan = relaxed_order pour garder les filtres justes.
"""
from __future__ import annotations

import math
import threading
from dataclasses import dataclass
from datetime import date
from typing import Protocol

TABLE = "extraits"
META_TABLE = "index_meta"


@dataclass(frozen=True)
class Chunk:
    """Un extrait indexé : texte, vecteur et métadonnées Drupal servant aux filtres et aux citations."""
    id: str
    text: str
    embedding: list[float]
    nid: int
    title: str
    url: str
    bundle: str
    service: str  # normalisé (minuscules, sans accents) ; "" pour les contenus sans service
    changed: date


@dataclass(frozen=True)
class Filters:
    bundle: str | None = None
    service: str | None = None  # déjà normalisé ; les contenus sans service restent inclus
    updated_after: date | None = None


class VectorStore(Protocol):
    def stored_key(self) -> str | None:
        """Clé de l'index stocké (version + modèle d'embeddings) ; None si l'index n'existe pas."""

    def replace(self, chunks: list[Chunk], key: str) -> None:
        """Remplace tout l'index, d'un seul coup : une recherche concurrente voit l'ancien ou le nouveau."""

    def query(self, embedding: list[float], k: int, filters: Filters) -> list[dict]:
        """Les k extraits les plus proches qui respectent les filtres, du plus proche au plus lointain."""


def _hit(chunk_text: str, nid: int, title: str, url: str, bundle: str, service: str, changed: date,
         score: float) -> dict:
    return {"text": chunk_text, "nid": nid, "title": title, "url": url, "bundle": bundle, "service": service,
            "changed": changed.isoformat(), "score": round(score, 3)}


# ---------------------------------------------------------------- en mémoire

def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def matches(chunk: Chunk, filters: Filters) -> bool:
    return ((not filters.bundle or chunk.bundle == filters.bundle)
            and (not filters.service or chunk.service in (filters.service, ""))
            and (not filters.updated_after or chunk.changed >= filters.updated_after))


class MemoryStore:
    """Index en mémoire du processus, perdu à l'arrêt : pour les tests et le lancement sans base de données."""

    def __init__(self) -> None:
        self._chunks: tuple[Chunk, ...] = ()
        self._key: str | None = None
        self._lock = threading.Lock()

    def stored_key(self) -> str | None:
        return self._key if self._chunks else None

    def replace(self, chunks: list[Chunk], key: str) -> None:
        with self._lock:
            self._chunks, self._key = tuple(chunks), key

    def query(self, embedding: list[float], k: int, filters: Filters) -> list[dict]:
        scored = sorted(((c, _cosine(embedding, c.embedding)) for c in self._chunks if matches(c, filters)),
                        key=lambda cs: cs[1], reverse=True)
        return [_hit(c.text, c.nid, c.title, c.url, c.bundle, c.service, c.changed, s) for c, s in scored[:k]]


# ---------------------------------------------------------------- PostgreSQL + pgvector

def where_clause(filters: Filters) -> tuple[str, list]:
    """Clause WHERE paramétrée (jamais de valeur dans le texte SQL) correspondant aux filtres."""
    parts, params = [], []
    if filters.bundle:
        parts.append("bundle = %s")
        params.append(filters.bundle)
    if filters.service:
        parts.append("service IN (%s, '')")
        params.append(filters.service)
    if filters.updated_after:
        parts.append("changed >= %s")
        params.append(filters.updated_after)
    return (" WHERE " + " AND ".join(parts)) if parts else "", params


def vector_literal(embedding: list[float]) -> str:
    """Format texte d'un vecteur pgvector ('[0.1,0.2,...]'), converti par ::vector côté serveur."""
    return "[" + ",".join(f"{float(x):.7g}" for x in embedding) + "]"


class PgStore:
    """Index dans PostgreSQL : une ligne par extrait, colonne embedding de type vector(dimension du modèle)."""

    def __init__(self, url: str) -> None:
        self._url = url

    def _connect(self):
        import psycopg
        return psycopg.connect(self._url, connect_timeout=10)

    def stored_key(self) -> str | None:
        with self._connect() as conn:
            exists = conn.execute("SELECT to_regclass(%s) IS NOT NULL", (META_TABLE,)).fetchone()[0]
            if not exists:
                return None
            row = conn.execute(f"SELECT value FROM {META_TABLE} WHERE key = 'index'").fetchone()
            return row[0] if row else None

    def replace(self, chunks: list[Chunk], key: str) -> None:
        dim = len(chunks[0].embedding) if chunks else 1
        # DDL transactionnelle : jusqu'au COMMIT, les recherches lisent l'ancienne table
        with self._connect() as conn, conn.transaction():
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            conn.execute(f"DROP TABLE IF EXISTS {TABLE}")
            conn.execute(f"""CREATE TABLE {TABLE} (
                id text PRIMARY KEY, nid integer NOT NULL, title text NOT NULL, url text NOT NULL,
                bundle text NOT NULL, service text NOT NULL, changed date NOT NULL, texte text NOT NULL,
                embedding vector({int(dim)}) NOT NULL)""")
            with conn.cursor() as cur:
                cur.executemany(
                    f"INSERT INTO {TABLE} (id, nid, title, url, bundle, service, changed, texte, embedding) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::vector)",
                    [(c.id, c.nid, c.title, c.url, c.bundle, c.service, c.changed, c.text,
                      vector_literal(c.embedding)) for c in chunks])
            conn.execute(f"CREATE TABLE IF NOT EXISTS {META_TABLE} (key text PRIMARY KEY, value text NOT NULL)")
            conn.execute(f"INSERT INTO {META_TABLE} (key, value) VALUES ('index', %s) "
                         "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value", (key,))

    def query(self, embedding: list[float], k: int, filters: Filters) -> list[dict]:
        where, params = where_clause(filters)
        vec = vector_literal(embedding)
        sql = (f"SELECT texte, nid, title, url, bundle, service, changed, 1 - (embedding <=> %s::vector) AS score "
               f"FROM {TABLE}{where} ORDER BY embedding <=> %s::vector LIMIT %s")
        with self._connect() as conn:
            rows = conn.execute(sql, [vec, *params, vec, k]).fetchall()
        return [_hit(*row) for row in rows]


def make_store(url: str) -> VectorStore:
    return PgStore(url) if url else MemoryStore()
