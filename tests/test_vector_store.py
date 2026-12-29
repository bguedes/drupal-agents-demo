"""Stockage des extraits vectorisés : en mémoire (toujours testé) et PostgreSQL + pgvector.

Le test PostgreSQL ne tourne que si TEST_VECTOR_DB_URL est renseignée, par exemple avec la base de la démo :
    TEST_VECTOR_DB_URL=postgresql://valmont:<mot de passe>@localhost:5433/agents python -m pytest tests/test_vector_store.py
Il travaille dans une base temporaire, supprimée à la fin : l'index de la démo n'est pas touché.
"""
import os
import uuid
from datetime import date

import pytest

from server.knowledge.vector_store import Chunk, Filters, MemoryStore, PgStore, matches, vector_literal, where_clause


def chunk(cid, vec, bundle="page", service="", changed=date(2026, 1, 1)):
    return Chunk(id=cid, text=f"texte {cid}", embedding=vec, nid=int(cid.split("-")[0]), title=f"Titre {cid}",
                 url=f"https://ville.test/{cid}", bundle=bundle, service=service, changed=changed)


CHUNKS = [chunk("1-0", [1.0, 0.0, 0.0], "page", "education", date(2024, 5, 1)),
          chunk("2-0", [0.9, 0.1, 0.0], "article", "", date(2026, 3, 1)),
          chunk("3-0", [0.0, 1.0, 0.0], "faq", "", date(2025, 1, 1)),
          chunk("4-0", [0.7, 0.0, 0.7], "page", "sport", date(2026, 2, 1))]


def test_where_clause_is_parameterized():
    assert where_clause(Filters()) == ("", [])
    sql, params = where_clause(Filters(bundle="page", service="education", updated_after=date(2026, 1, 1)))
    assert sql == " WHERE bundle = %s AND service IN (%s, '') AND changed >= %s"
    assert params == ["page", "education", date(2026, 1, 1)]


def test_vector_literal():
    assert vector_literal([0.5, 1, -2e-9]) == "[0.5,1,-2e-09]"


def test_service_filter_keeps_contents_without_service():
    f = Filters(service="education")
    assert [c.id for c in CHUNKS if matches(c, f)] == ["1-0", "2-0", "3-0"]


def test_memory_store_ranks_and_filters():
    store = MemoryStore()
    assert store.stored_key() is None
    store.replace(CHUNKS, "v4:fake")
    assert store.stored_key() == "v4:fake"
    assert [h["nid"] for h in store.query([1.0, 0.0, 0.0], 3, Filters())] == [1, 2, 4]
    hits = store.query([1.0, 0.0, 0.0], 5, Filters(updated_after=date(2026, 1, 1)))
    assert [h["nid"] for h in hits] == [2, 4]
    assert hits[0]["changed"] == "2026-03-01" and hits[0]["score"] > hits[1]["score"]
    assert store.query([1.0, 0.0, 0.0], 5, Filters(bundle="faq"))[0]["text"] == "texte 3-0"


PG_URL = os.getenv("TEST_VECTOR_DB_URL", "")


@pytest.mark.skipif(not PG_URL, reason="TEST_VECTOR_DB_URL non renseignée : pas de PostgreSQL pour ce test")
def test_pg_store_matches_memory_store():
    import psycopg
    from psycopg.conninfo import conninfo_to_dict, make_conninfo
    name = f"test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(PG_URL, autocommit=True) as conn:
        conn.execute(f"CREATE DATABASE {name}")
    store = PgStore(make_conninfo(**{**conninfo_to_dict(PG_URL), "dbname": name}))
    try:
        assert store.stored_key() is None
        store.replace(CHUNKS, "v4:fake")
        assert store.stored_key() == "v4:fake"
        memory = MemoryStore()
        memory.replace(CHUNKS, "v4:fake")
        for filters in (Filters(), Filters(service="education"), Filters(bundle="page"),
                        Filters(updated_after=date(2026, 1, 1))):
            pg_hits = store.query([1.0, 0.0, 0.0], 3, filters)
            assert [h["nid"] for h in pg_hits] == [h["nid"] for h in memory.query([1.0, 0.0, 0.0], 3, filters)]
        store.replace(CHUNKS[:1], "v5:fake")  # remplacement complet
        assert store.stored_key() == "v5:fake" and len(store.query([0.0, 1.0, 0.0], 5, Filters())) == 1
    finally:
        with psycopg.connect(PG_URL, autocommit=True) as conn:
            conn.execute(f"DROP DATABASE {name} WITH (FORCE)")
