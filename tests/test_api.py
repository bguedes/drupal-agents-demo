"""Tests de l'API du site (sans LLM : run_turn_traced est simulé)."""
import json
import os
import sys
from pathlib import Path

os.environ["EMBED_MODEL"] = "fake"
os.environ["DRUPAL_BASE_URL"] = ""  # contenus lus dans l'export JSON:API local
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient

import pytest

from server.api import app as api

client = TestClient(api.app)


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    monkeypatch.setattr(api, "chat_limiter", api.RateLimiter(100))
    monkeypatch.setattr(api, "feedback_limiter", api.RateLimiter(100))
    monkeypatch.setattr(api, "llm_slots", api.threading.BoundedSemaphore(2))
    monkeypatch.setattr(api, "ADMIN_TOKEN", "")
    monkeypatch.setattr(api, "get_graph", lambda: None)


TOKEN = "jeton-de-test"
INTERNAL = {"Authorization": f"Bearer {TOKEN}"}


def _fake_turn(monkeypatch, answer="Réponse", fail=False, steps=(), trace_id=None):
    """Remplace run_turn_traced : rejoue des étapes (node, item) puis renvoie la réponse."""
    calls = []

    def run_turn_traced(graph, question, mode, thread_id, on_event=None):
        calls.append({"question": question, "mode": mode, "thread_id": thread_id})
        for node, item in steps:
            on_event(node, item)
        if fail:
            raise RuntimeError("serveur de modèles injoignable sur 10.0.0.1:1234")
        return api.G.TurnResult(answer=answer, trace_id=trace_id)

    monkeypatch.setattr(api.G, "run_turn_traced", run_turn_traced)
    return calls


def _events(resp) -> list[tuple[str, dict]]:
    """Découpe un flux SSE en (événement, données)."""
    out = []
    for block in resp.text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if not line.startswith(":"))
        if lines:
            out.append((lines["event"], json.loads(lines["data"])))
    return out


def _answer(resp) -> dict:
    return next(data for event, data in _events(resp) if event == "answer")


def test_chat_streams_steps_then_answer(monkeypatch):
    from langchain_core.messages import AIMessage, ToolMessage
    steps = [
        ("routeur", "info"),
        ("agent_info", AIMessage("", tool_calls=[{"name": "get_opening_hours", "args": {"service": "mairie"}, "id": "1"}])),
        ("outils_info", ToolMessage("- Accueil : 8h30-12h", tool_call_id="1", name="get_opening_hours")),
        ("agent_info", AIMessage("La mairie ouvre à 8h30.", response_metadata={"liens_retires": ["https://faux.fr"]})),
    ]
    calls = _fake_turn(monkeypatch, "La mairie ouvre à 8h30.", steps=steps)
    resp = client.post("/api/chat", json={"question": "  Horaires de la mairie ?  "})
    assert resp.status_code == 200 and resp.headers["content-type"].startswith("text/event-stream")
    assert resp.headers["x-accel-buffering"] == "no"
    events = _events(resp)
    assert [e for e, _ in events] == ["start", "route", "tool_call", "tool_result", "guardrail", "answer"]
    start, route, call, result, guard, answer = (d for _, d in events)
    assert len(start["thread_id"]) == 32 and start["mode"] == "citoyen"
    assert route == {"node": "routeur", "route": "info"}
    assert call["name"] == "get_opening_hours" and call["args"] == {"service": "mairie"}
    assert result == {"node": "outils_info", "name": "get_opening_hours"}  # contenu réservé à la console interne
    assert guard["name"] == "liens_retires" and guard["details"] == ["https://faux.fr"]
    assert answer["answer"] == "La mairie ouvre à 8h30." and answer["thread_id"] == start["thread_id"]
    assert calls == [{"question": "Horaires de la mairie ?", "mode": "citoyen", "thread_id": start["thread_id"]}]


def test_tool_results_content_only_for_internal_console(monkeypatch):
    from langchain_core.messages import ToolMessage
    steps = [("outils_demarches", ToolMessage("Demande VLM-2026-0003 : statut « En cours »", tool_call_id="1",
                                              name="get_request_status"))]
    _fake_turn(monkeypatch, steps=steps)
    monkeypatch.setattr(api, "ADMIN_TOKEN", TOKEN)
    public = dict(_events(client.post("/api/chat", json={"question": "q"})))["tool_result"]
    assert "content" not in public
    internal = dict(_events(client.post("/api/chat", json={"question": "q"}, headers=INTERNAL)))["tool_result"]
    assert "En cours" in internal["content"]


def test_slot_released_even_if_stream_is_never_read(monkeypatch):
    """Client parti avant la lecture du flux : le tour tourne quand même et rend son créneau LLM."""
    import threading as th
    done = th.Event()

    def run_turn_traced(graph, question, mode, thread_id, on_event=None):
        done.set()
        return api.G.TurnResult(answer="ok")

    monkeypatch.setattr(api.G, "run_turn_traced", run_turn_traced)
    slots = th.BoundedSemaphore(1)
    slots.acquire()
    stream = api.chat_stream.stream_turn(None, "q", "citoyen", "t" * 32, release=slots.release)
    assert done.wait(5)  # le thread a démarré sans que le générateur soit itéré
    assert slots.acquire(timeout=5)
    stream.close()


def test_chat_fallback_guardrail_is_streamed(monkeypatch):
    from langchain_core.messages import AIMessage
    repli = AIMessage("", tool_calls=[{"name": "search_site", "args": {"query": "q"}, "id": "r"}],
                      response_metadata={"repli_harness": True})
    _fake_turn(monkeypatch, steps=[("agent_info", repli)])
    events = _events(client.post("/api/chat", json={"question": "q"}))
    assert [e for e, _ in events][1:3] == ["guardrail", "tool_call"]
    assert events[1][1]["name"] == "recherche_de_repli"


def test_chat_keeps_thread(monkeypatch):
    calls = _fake_turn(monkeypatch)
    tid = "0123456789abcdef0123456789abcdef"
    resp = client.post("/api/chat", json={"question": "Et le samedi ?", "thread_id": tid})
    assert _answer(resp)["thread_id"] == tid and calls[0]["thread_id"] == tid


def test_editorial_mode_requires_internal_token(monkeypatch):
    calls = _fake_turn(monkeypatch)
    body = {"question": "Liste les contenus obsolètes", "mode": "editorial"}
    assert client.post("/api/chat", json=body).status_code == 403  # pas de jeton configuré
    monkeypatch.setattr(api, "ADMIN_TOKEN", TOKEN)
    assert client.post("/api/chat", json=body, headers={"Authorization": "Bearer mauvais"}).status_code == 403
    assert client.post("/api/chat", json=body, headers=INTERNAL).status_code == 200
    assert [c["mode"] for c in calls] == ["editorial"]


def test_trace_url_only_for_internal_console(monkeypatch):
    tid = "f" * 32
    _fake_turn(monkeypatch, trace_id=tid)
    monkeypatch.setattr(api.tracing, "trace_url", lambda t: f"http://localhost:3000/project/p/traces/{t}")
    monkeypatch.setattr(api, "ADMIN_TOKEN", TOKEN)
    public = _answer(client.post("/api/chat", json={"question": "q"}))
    assert public["trace_id"] == tid and public["trace_url"] is None  # le site public ne voit pas Langfuse
    internal = _answer(client.post("/api/chat", json={"question": "q"}, headers=INTERNAL))
    assert internal["trace_url"].endswith(tid)


def test_chat_rejects_invalid_input():
    assert client.post("/api/chat", json={"question": "   "}).status_code == 422
    assert client.post("/api/chat", json={"question": "x" * 1001}).status_code == 422
    assert client.post("/api/chat", json={"question": "ok", "thread_id": "../etc"}).status_code == 422
    assert client.post("/api/chat", json={"question": "ok", "thread_id": "aaaaaaaa"}).status_code == 422
    assert client.post("/api/chat", json={"question": "ok", "mode": "admin"}).status_code == 422


def test_chat_llm_down_streams_generic_error_and_frees_slot(monkeypatch):
    _fake_turn(monkeypatch, fail=True)
    monkeypatch.setattr(api, "llm_slots", api.threading.BoundedSemaphore(1))
    resp = client.post("/api/chat", json={"question": "Horaires ?"})
    events = _events(resp)
    assert events[-1][0] == "error" and "10.0.0.1" not in resp.text
    assert api.llm_slots.acquire(blocking=False)  # le créneau LLM a été rendu
    api.llm_slots.release()


def test_health(monkeypatch):
    monkeypatch.setattr(api.tracing, "enabled", lambda: False)
    assert client.get("/api/health").json() == {"status": "ok", "langfuse": False}


def test_chat_makes_site_links_relative(monkeypatch):
    from server.core import config
    _fake_turn(monkeypatch, f"Voir [la piscine]({config.SITE_URL}/sport/piscine).")
    assert _answer(client.post("/api/chat", json={"question": "Piscine ?"}))["answer"] == \
        "Voir [la piscine](/sport/piscine)."


def test_feedback_records_score(monkeypatch):
    recorded = []
    monkeypatch.setattr(api.tracing, "record_feedback",
                        lambda trace_id, positive, comment="": recorded.append((trace_id, positive, comment)) or True)
    tid = "a" * 32
    resp = client.post("/api/feedback", json={"trace_id": tid, "positive": False, "comment": " Pas clair "})
    assert resp.json() == {"recorded": True} and recorded == [(tid, False, "Pas clair")]
    assert client.post("/api/feedback", json={"trace_id": "pas-un-id", "positive": True}).status_code == 422


def test_internal_routes_disabled_without_token_and_protected_with_it(monkeypatch):
    monkeypatch.setattr(api.tools.config, "CRM_FILE", Path(api.tools.config.DATA_DIR / "crm" / "absent.json"))
    assert client.post("/api/reindex").status_code == 403
    assert client.get("/api/requests").status_code == 403
    monkeypatch.setattr(api, "ADMIN_TOKEN", TOKEN)
    assert client.get("/api/requests").status_code == 401
    monkeypatch.setattr(api.tools, "refresh", lambda: 321)
    assert client.post("/api/reindex", headers=INTERNAL).json() == {"chunks": 321}
    demandes = client.get("/api/requests", params={"limit": 3}, headers=INTERNAL).json()
    assert len(demandes) == 3 and demandes[0]["numero"] == "VLM-2026-0006"  # plus récente d'abord
    assert {"nom", "email", "statut"} <= demandes[0].keys()


# ---------------------------------------------------------------- contenus (export JSON:API local)

def test_articles_sorted_and_paginated():
    body = client.get("/api/articles?limit=3").json()
    assert body["total"] == 12 and len(body["items"]) == 3
    dates = [i["changed"] for i in body["items"]]
    assert dates == sorted(dates, reverse=True)
    first = body["items"][0]
    assert first["alias"].startswith("/actualites/") and first["category"] and first["excerpt"]
    nxt = client.get("/api/articles?limit=3&offset=3").json()["items"]
    assert nxt[0]["nid"] not in {i["nid"] for i in body["items"]}
    assert client.get("/api/articles?limit=500").status_code == 422


def test_alerts_use_reference_date(monkeypatch):
    monkeypatch.setenv("TODAY", "2026-12-19")
    titles = [a["title"] for a in client.get("/api/alerts").json()]
    assert titles[0].startswith("Coupure d'eau") and any("piscine" in t.lower() for t in titles)
    assert not any("cantine" in t.lower() for t in titles)


def test_demarches_list():
    items = client.get("/api/demarches").json()
    aliases = {i["alias"] for i in items}
    assert "/demarches/carte-identite-passeport" in aliases and "/sport/piscine" not in aliases


def test_events_upcoming_only(monkeypatch):
    monkeypatch.setenv("TODAY", "2026-12-19")
    body = client.get("/api/events", params={"limit": 3}).json()
    assert body["total"] == 5 and body["limit"] == 3  # le Téléthon (5-6 décembre) est passé
    first = body["items"][0]
    assert first["title"].startswith("Concert de Noël") and first["date_start"] == "2026-12-20"
    assert first["place"] == "Église Saint-Martin" and first["category"] == "Concert" and first["date_end"] is None
    assert [e["date_start"] for e in body["items"]] == sorted(e["date_start"] for e in body["items"])
    last = client.get("/api/events", params={"limit": 3, "offset": 3}).json()["items"]
    assert [e["date_start"] for e in last] == ["2027-02-01", "2027-03-11"] and last[0]["date_end"] == "2027-02-28"
    assert client.get("/api/events", params={"limit": 0}).status_code == 422


def test_publications_latest_first():
    latest = client.get("/api/publications").json()
    assert len(latest) == 1 and latest[0]["number"] == 58
    assert latest[0]["period"] == "Décembre 2026 – Janvier 2027" and "budget 2027" in latest[0]["excerpt"]
    assert [p["number"] for p in client.get("/api/publications", params={"limit": 5}).json()] == [58, 57, 56]


def test_event_detail_has_date_and_place():
    body = client.get("/api/content", params={"alias": "/agenda/exposition-la-seine-au-fil-des-saisons"}).json()
    assert body["bundle"] == "evenement" and body["category"] == "Exposition"
    assert (body["date_start"], body["date_end"], body["place"]) == ("2027-02-01", "2027-02-28", "Hall de l'hôtel de ville")
    article = client.get("/api/content", params={"alias": "/sport/piscine"}).json()
    assert article["date_start"] is None and article["place"] == ""


def test_content_by_alias():
    body = client.get("/api/content", params={"alias": "/sport/piscine"}).json()
    assert body["title"] == "Piscine municipale des Tilleuls" and "<p>" in body["body_html"]
    assert client.get("/api/content", params={"alias": "/nexiste/pas"}).status_code == 404
    assert client.get("/api/content", params={"alias": "javascript:alert(1)"}).status_code == 422


def test_drupal_down_returns_503(monkeypatch):
    def boom():
        raise ConnectionError("Drupal arrêté")
    monkeypatch.setattr(api, "store", api.content.NodeStore(loader=boom))
    resp = client.get("/api/articles")
    assert resp.status_code == 503 and "Drupal arrêté" not in resp.text


def test_chat_rate_limited_per_ip(monkeypatch):
    calls = _fake_turn(monkeypatch)
    monkeypatch.setattr(api, "chat_limiter", api.RateLimiter(2))
    codes = [client.post("/api/chat", json={"question": "q"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429] and len(calls) == 2


def test_chat_busy_when_all_llm_slots_taken(monkeypatch):
    monkeypatch.setattr(api, "llm_slots", api.threading.BoundedSemaphore(1))
    api.llm_slots.acquire()
    try:
        assert client.post("/api/chat", json={"question": "q"}).status_code == 429
    finally:
        api.llm_slots.release()


def test_rate_limiter_window_slides():
    now = [0.0]
    limiter = api.RateLimiter(1, clock=lambda: now[0])
    assert limiter.allow("a") and not limiter.allow("a") and limiter.allow("b")
    now[0] = 61
    assert limiter.allow("a")


def test_content_alias_accepts_drupal_characters():
    assert client.get("/api/content", params={"alias": "/Mairie/Plan.v2%C3%A9"}).status_code == 404
