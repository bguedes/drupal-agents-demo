"""Tests sans serveur de modèles : données, outils, lecture JSON:API et graphe (LLM simulé).

    EMBED_MODEL=fake python -m pytest tests -q
"""
import os
import sys
from pathlib import Path

os.environ["EMBED_MODEL"] = "fake"
os.environ["TODAY"] = "2026-12-15"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import tempfile

import pytest
from pydantic import ValidationError

from server.core import config

config.VECTOR_DB_URL = ""  # index en mémoire : aucun serveur
config.CRM_FILE = Path(tempfile.mkdtemp()) / "demandes.json"

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from server.agents import graph as G, guardrails as R
from server.knowledge import index
from server.knowledge.drupal_client import load_nodes
from server.tools import crm, editorial, practical, search, site_checks


def test_load_and_index():
    nodes = load_nodes()
    assert len(nodes) == 63  # 28 pages, 12 actualités, 14 FAQ, 6 événements, 3 publications
    assert index.build_index() > 63
    hits = index.search("tarifs cantine quotient familial", k=5)
    assert any("cantine" in h["title"].lower() for h in hits)


def test_tools():
    assert "9h-12h" in practical.get_opening_hours.invoke({"service": "mairie"})
    stale = editorial.list_stale_content.invoke({"months": 12})
    assert "Inscriptions scolaires" in stale.split("2. Contenus sans meta description")[1]
    audit = editorial.audit_page.invoke({"page": "Inscriptions scolaires"})
    assert "2023" in audit
    comp = editorial.compare_sources.invoke({"topic": "tarifs de la cantine"})
    assert "2026" in comp and "2024" in comp
    stale = editorial.list_stale_content.invoke({"months": 12})
    assert "Conclure un PACS" in stale and "Jardins familiaux" in stale
    with pytest.raises(ValidationError):  # refusé par le schéma avant l'exécution (voir test_schemas.py)
        crm.create_request.invoke({"category": "voirie", "description": "x", "citizen_name": "A",
                                     "citizen_email": "pas-un-mail"})
    ok = crm.create_request.invoke({"category": "voirie", "description": "Lampadaire en panne 12 rue Pasteur",
                                      "citizen_name": "Jean Test", "citizen_email": "jean@example.com"})
    num = ok.split("numéro ")[1].split(",")[0]
    assert num == "VLM-2026-0007"  # numérotation à la suite de l'historique fictif
    assert "Nouvelle" in crm.get_request_status.invoke({"request_number": num})
    assert "En cours" in crm.get_request_status.invoke({"request_number": "VLM-2026-0003"})


def test_create_request_numbers_are_unique_under_concurrency():
    """Deux tours de l'API en parallèle : numéros distincts, aucune demande perdue."""
    from concurrent.futures import ThreadPoolExecutor
    args = {"category": "voirie", "description": "Lampadaire", "citizen_name": "A B", "citizen_email": "a@example.com"}
    before = len(crm.load_crm())
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: crm.create_request.invoke(args), range(8)))
    numbers = [r.split("numéro ")[1].split(",")[0] for r in results]
    assert len(set(numbers)) == 8 and len(crm.load_crm()) == before + 8


def test_search_filters():
    faq_only = index.search("passeport délai", k=5, bundle="faq")
    assert faq_only and all(h["bundle"] == "faq" for h in faq_only)
    educ = index.search("inscription", k=5, service="education")  # sans accent : normalisé
    assert educ and all(h["service"] in ("education", "") for h in educ)
    recent = index.search("tarifs", k=5, updated_after="2026-01-01")
    assert recent and all(h["changed"] >= "2026-01-01" for h in recent)
    combined = index.search("tarifs", k=5, bundle="article", updated_after="2025-12-01")
    assert combined and all(h["bundle"] == "article" for h in combined)
    # filtre trop strict : l'outil élargit et le signale
    out = search.search_site.invoke({"query": "piscine", "content_type": "page", "service": "service inexistant"})
    assert "sans filtre" in out


def test_query_content():
    out = search.query_content.invoke({"service": "Éducation", "fields": "titre,mise_a_jour"})
    assert "2 contenu(s)" in out and "Inscriptions scolaires" in out
    out = search.query_content.invoke({"content_type": "article", "updated_after": "2026-10-01"})
    assert "Fermeture de la piscine" in out and "Encombrants" not in out
    out = search.query_content.invoke({"tag": "tarifs", "fields": "titre,type"})
    assert "Actualité" in out and "Page démarche" in out
    out = search.query_content.invoke({"content_type": "page", "fields": "titre,meta_description"})
    assert "Conclure un PACS | meta_description : " in out  # champ vide rendu sans erreur
    assert "Aucun contenu" in search.query_content.invoke({"service": "spatial"})
    assert "9h-12h" in practical.get_opening_hours.invoke({"service": "mairie"})  # l'outil dédié reste


def test_resolve_tags_from_real_drupal():
    """Format renvoyé par un vrai Drupal avec ?include=field_tags : étiquettes en relations + « included »."""
    from server.knowledge.drupal_client import _parse, resolve_tags
    doc = {
        "data": [{
            "type": "node--page", "id": "u1",
            "attributes": {"drupal_internal__nid": 1, "title": "Piscine", "status": True,
                           "changed": "2026-05-22T09:00:00+01:00", "path": {"alias": "/sport/piscine", "pid": 3},
                           "body": {"value": "<p>Bassin</p>", "format": "basic_html", "processed": "<p>Bassin</p>"},
                           "field_service": "Sport", "field_horaires": "9h-13h", "field_meta_description": None},
            "relationships": {"field_tags": {"data": [{"type": "taxonomy_term--tags", "id": "t1"},
                                                      {"type": "taxonomy_term--tags", "id": "t2"}]}},
        }],
        "included": [{"type": "taxonomy_term--tags", "id": "t1", "attributes": {"name": "piscine"}},
                     {"type": "taxonomy_term--tags", "id": "t2", "attributes": {"name": "sport"}}],
    }
    node = _parse(resolve_tags(doc)[0])
    assert node.tags == ["piscine", "sport"] and node.url.endswith("/sport/piscine")
    assert node.meta_description == ""  # vide dans Drupal = à signaler, pas « champ absent »


def test_agenda_tool_and_event_chunks():
    # TODAY=2026-12-15 : le Téléthon (5-6 décembre) est passé, le concert du 20 décembre est à venir
    agenda = practical.get_agenda.invoke({})
    assert "Téléthon" not in agenda and "Concert de Noël" in agenda
    assert "le dimanche 20 décembre 2026, Église Saint-Martin" in agenda and "/agenda/" in agenda
    expo = practical.get_agenda.invoke({"category": "exposition"})
    assert "du lundi 1er février 2027 au dimanche 28 février 2027" in expo and "Concert" not in expo
    january = practical.get_agenda.invoke({"start_date": "2027-01-01", "end_date": "2027-01-31"})
    assert "vœux" in january and "Nuit de la lecture" in january and "Exposition" not in january
    with pytest.raises(ValidationError):  # format de date refusé par le schéma de l'outil
        practical.get_agenda.invoke({"start_date": "28/01/2027"})
    assert "Aucun" in practical.get_agenda.invoke({"category": "rodéo"})
    hits = index.search("quand a lieu la prochaine séance du conseil municipal", k=5, bundle="evenement")
    assert hits and all(h["bundle"] == "evenement" for h in hits)
    listing = search.query_content.invoke({"content_type": "magazine", "fields": "titre,type"})
    assert "Valmont le Mag n°58" in listing and "Publication" in listing


def test_parse_event_and_publication_fields():
    from server.knowledge.drupal_client import _parse
    base = {"drupal_internal__nid": 9, "title": "T", "status": True, "changed": "2026-12-01T09:00:00+01:00",
            "path": {"alias": "/agenda/t"}, "body": {"value": ""}}
    ev = _parse({"type": "node--evenement", "id": "e", "attributes": {
        **base, "field_date_debut": "2027-02-01", "field_date_fin": None, "field_lieu": "Hall",
        "field_categorie": "Exposition"}})
    assert (ev.date_start.isoformat(), ev.date_end, ev.place, ev.category) == ("2027-02-01", None, "Hall", "Exposition")
    pub = _parse({"type": "node--publication", "id": "p", "attributes": {
        **base, "field_numero": "58", "field_periode": "Déc.", "field_date_parution": "2026-12-01T00:00:00+01:00"}})
    assert (pub.issue_number, pub.period, pub.published.isoformat()) == (58, "Déc.", "2026-12-01")
    bad = _parse({"type": "node--evenement", "id": "b", "attributes": {**base, "field_date_debut": "pas une date"}})
    assert bad.date_start is None


def test_missing_bundle_in_real_drupal_is_skipped(monkeypatch):
    """Drupal installé avant l'ajout des types evenement/publication : JSON:API répond 404, on ignore ce type."""
    import httpx

    from server.knowledge import drupal_client

    def handler(request):
        if "/node/evenement" in request.url.path:
            return httpx.Response(404, json={"errors": []})
        return httpx.Response(200, json={"data": [], "links": {}})

    real_client = httpx.Client
    monkeypatch.setattr(drupal_client.httpx, "Client",
                        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(drupal_client.config, "DRUPAL_BASE_URL", "http://drupal.test")
    assert drupal_client._fetch_http("evenement") == []
    assert drupal_client._fetch_http("page") == []


def test_sanitize_links():
    real = config.SITE_URL + "/education/restauration-scolaire"
    text = (f"Voir [la page cantine]({real}) ou [le formulaire]({config.SITE_URL}/contact). "
            f"Sources : {real}, {config.SITE_URL}/invente.")
    out, removed = site_checks.sanitize_links(text)
    assert f"[la page cantine]({real})" in out and "le formulaire" in out and "/contact" not in out
    assert real in out and "/invente" not in out and out.endswith(".")
    assert sorted(removed) == sorted([config.SITE_URL + "/contact", config.SITE_URL + "/invente"])


def test_drupal_http_client_follows_pages_and_resolves_tags(monkeypatch):
    """Lecture d'un vrai Drupal par JSON:API, simulée par un transport httpx : pagination (links.next), noms des
    étiquettes de taxonomie (included), relecture sans include si le type n'a pas d'étiquettes, type absent ignoré."""
    import httpx

    from server.knowledge import drupal_client

    def node(nid, title, tag_ids=None):
        item = {"type": "node--article", "id": f"uuid-{nid}",
                "attributes": {"drupal_internal__nid": nid, "title": title, "status": True}}
        if tag_ids is not None:
            item["relationships"] = {"field_tags": {"data": [{"type": "taxonomy_term--tags", "id": t}
                                                             for t in tag_ids]}}
        return item

    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        bundle, query = request.url.path.rsplit("/", 1)[-1], request.url.params
        if bundle == "absent":
            return httpx.Response(404)
        if bundle == "faq" and "include" in query:
            return httpx.Response(400)  # pas de champ field_tags sur ce type
        if bundle == "faq":
            return httpx.Response(200, json={"data": [node(3, "Question")], "links": {}})
        if query.get("page[offset]") == "1":
            return httpx.Response(200, json={"data": [node(2, "Deuxième", ["t2"])], "links": {},
                                             "included": [{"type": "taxonomy_term--tags", "id": "t2",
                                                           "attributes": {"name": "Travaux"}}]})
        nxt = str(request.url.copy_merge_params({"page[offset]": "1"}))
        return httpx.Response(200, json={"data": [node(1, "Premier", ["t1", "inconnu"])],
                                         "links": {"next": {"href": nxt}},
                                         "included": [{"type": "taxonomy_term--tags", "id": "t1",
                                                       "attributes": {"name": "Voirie"}}]})

    real_client = httpx.Client
    monkeypatch.setattr(drupal_client.httpx, "Client",
                        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(config, "DRUPAL_BASE_URL", "http://drupal.test/")

    articles = drupal_client._fetch_http("article")
    assert [a["attributes"]["title"] for a in articles] == ["Premier", "Deuxième"]
    assert [a["attributes"]["field_tags"] for a in articles] == [["Voirie"], ["Travaux"]]
    assert seen[0].startswith("http://drupal.test/jsonapi/node/article?filter[status]=1&include=field_tags")
    assert [f["attributes"]["title"] for f in drupal_client._fetch_http("faq")] == ["Question"]
    assert drupal_client._fetch_http("absent") == []


class ScriptedLLM:
    """Simule un LLM : route en JSON, puis un appel d'outil, puis une réponse."""

    def __init__(self, route, tool_name, tool_args):
        self.route, self.tool_name, self.tool_args = route, tool_name, tool_args

    def bind(self, **_):
        return self

    def bind_tools(self, _tools, **_):
        return self

    def invoke(self, messages):
        sys_prompt = messages[0].content
        if sys_prompt.startswith("Tu es le routeur"):
            return AIMessage(f'{{"route": "{self.route}"}}')
        if any(m.type == "tool" for m in messages[-1:]):
            return AIMessage("Réponse finale fondée sur les outils.")
        return AIMessage("", tool_calls=[{"name": self.tool_name, "args": self.tool_args, "id": "call_1"}])


def _run(monkeypatch, llm, question, mode):
    monkeypatch.setattr(G, "llm", lambda: llm)
    events = []
    answer = G.run_turn(G.build_graph(), question, mode, "t", on_event=lambda n, m: events.append(n))
    return answer, events


def test_graph_info(monkeypatch):
    answer, events = _run(monkeypatch, ScriptedLLM("info", "get_opening_hours", {"service": "piscine"}),
                          "Horaires de la piscine ?", "citoyen")
    assert events[:3] == ["routeur", "agent_info", "outils_info"] and answer.startswith("Réponse finale")


def test_graph_demarche(monkeypatch):
    _, events = _run(monkeypatch, ScriptedLLM("demarche", "get_request_status", {"request_number": "VLM-2026-0001"}),
                     "Où en est ma demande VLM-2026-0001 ?", "citoyen")
    assert "outils_demarches" in events


class GivesUpLLM:
    """Reproduit le cas réel : mauvais outil, filtres trop stricts, puis abandon sans chercher dans le site."""

    def bind(self, **_):
        return self

    def bind_tools(self, _tools, **_):
        return self

    def invoke(self, messages):
        if messages[0].content.startswith("Tu es le routeur"):
            return AIMessage('{"route": "info"}')
        tools_seen = [m.name for m in messages if m.type == "tool"]
        if not tools_seen:
            return AIMessage("", tool_calls=[{"name": "query_content", "id": "c1", "args": {
                "content_type": "faq", "service": "Éducation", "title_contains": "cantine"}}])
        if "search_site" in tools_seen:
            return AIMessage("La cantine coûte 3,80 euros (tranche C).")
        return AIMessage("Je n'ai pas trouvé d'information.")


def test_harness_fallback_search(monkeypatch):
    monkeypatch.setattr(G, "llm", lambda: GivesUpLLM())
    graph, seen = G.build_graph(), []
    answer = G.run_turn(graph, "Combien coûte la cantine pour un QF de 1 500 euros ?", "citoyen", "fb",
                        on_event=lambda n, m: seen.append(m))
    assert "3,80" in answer
    assert any(isinstance(m, AIMessage) and m.response_metadata.get("repli_harness") for m in seen)
    # pas de repli quand le modèle a déjà cherché dans le site
    assert not R.needs_fallback_search([HumanMessage("q"), ToolMessage("x", tool_call_id="1", name="search_site")])


def test_service_filter_keeps_news_and_faq():
    hits = index.search("nouveaux tarifs cantine 2026", k=8, service="Éducation")
    assert any(h["bundle"] == "article" for h in hits)


def test_graph_editorial_and_offtopic(monkeypatch):
    _, events = _run(monkeypatch, ScriptedLLM("info", "list_stale_content", {"months": 12}),
                     "Contenus obsolètes ?", "editorial")
    assert events[0] == "agent_editorial" and "routeur" not in events
    answer, _ = _run(monkeypatch, ScriptedLLM("hors_sujet", "", {}), "Recette de la tarte tatin ?", "citoyen")
    assert "Valmont" in answer
