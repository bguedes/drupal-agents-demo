"""Règles d'affichage des contenus (fonctions pures) et cache des nœuds."""
import os
import sys
from datetime import date
from pathlib import Path

os.environ["EMBED_MODEL"] = "fake"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from server.knowledge import content
from server.knowledge.drupal_client import Node


def node(nid=1, bundle="article", tags=(), changed=date(2026, 12, 1), alias="/actualites/x", body="<p>Texte</p>",
         meta=None, title="Titre"):
    return Node(nid=nid, uuid=str(nid), bundle=bundle, title=title, url="https://site" + alias, changed=changed,
                body_html=body, tags=list(tags), meta_description=meta, alias=alias)


def test_category_first_known_tag_wins_and_ignores_accents():
    assert content.category_for(["inconnu", "Ecole", "travaux"]) == "Enfance"
    assert content.category_for(["rien"]) == content.DEFAULT_CATEGORY


def test_excerpt_prefers_meta_then_cuts_on_word():
    assert content.excerpt(node(meta="Résumé")) == "Résumé"
    long = node(body="<h2>Titre</h2><p>" + "mot " * 100 + "</p>")
    out = content.excerpt(long, max_chars=30)
    assert out.endswith("…") and len(out) <= 31 and "##" not in out


def test_alerts_window_and_tags():
    today = date(2026, 12, 19)
    nodes = [node(1, tags=["travaux"], changed=date(2026, 12, 10)),
             node(2, tags=["travaux"], changed=date(2026, 10, 1)),      # trop ancien
             node(3, tags=["cantine"], changed=date(2026, 12, 15)),     # pas une alerte
             node(4, tags=["piscine"], changed=date(2026, 12, 25)),     # dans le futur
             node(5, bundle="page", tags=["travaux"], changed=date(2026, 12, 10))]
    assert [t.nid for t in content.alerts(nodes, today)] == [1]


def test_latest_articles_only_articles():
    nodes = [node(1, changed=date(2026, 1, 1)), node(2, changed=date(2026, 6, 1)), node(3, bundle="page")]
    items, total = content.latest_articles(nodes, limit=10)
    assert total == 2 and [t.nid for t in items] == [2, 1]


def test_find_by_alias_tolerates_slashes():
    nodes = [node(7, alias="/sport/piscine")]
    assert content.find_by_alias(nodes, "sport/piscine/").nid == 7
    assert content.find_by_alias(nodes, "/autre") is None


def event(nid, start, end=None, category="", tags=(), title="Événement"):
    return Node(nid=nid, uuid=str(nid), bundle="evenement", title=title, url="https://site/agenda/x", changed=date(2026, 11, 1),
                body_html="<p>Texte</p>", tags=list(tags), alias=f"/agenda/{nid}", date_start=start, date_end=end,
                category=category, place="Salle")


def test_upcoming_events_keeps_running_events_and_sorts_by_start():
    today = date(2026, 12, 19)
    nodes = [event(1, date(2027, 1, 9)),
             event(2, date(2026, 12, 5), date(2026, 12, 6)),         # terminé
             event(3, date(2026, 12, 1), date(2026, 12, 31)),        # en cours : gardé
             event(4, None),                                          # sans date : ignoré
             event(5, date(2026, 12, 19)),                            # aujourd'hui : gardé
             node(6, tags=["événement"], changed=date(2026, 12, 20))]  # actualité, pas un événement
    items, total = content.upcoming_events(nodes, today, limit=2)
    assert total == 3 and [e.nid for e in items] == [3, 5]
    rest, _ = content.upcoming_events(nodes, today, limit=2, offset=2)
    assert [e.nid for e in rest] == [1]


def test_events_between_bounds_and_category_fallback():
    nodes = [event(1, date(2027, 1, 9), category="Vie municipale"), event(2, date(2027, 2, 1), tags=["noël"])]
    assert [n.nid for n in content.events_between(nodes, date(2027, 1, 1), date(2027, 1, 31))] == [1]
    assert content.to_event(nodes[0]).category == "Vie municipale"
    assert content.to_event(nodes[1]).category == "Sortir"  # déduite des étiquettes


def test_latest_publications_by_release_date():
    def pub(nid, published, number):
        return Node(nid=nid, uuid=str(nid), bundle="publication", title=f"Mag {number}", url="u", changed=date(2026, 1, 1),
                    body_html="<p>Sommaire</p>", alias=f"/publications/{nid}", issue_number=number, period="P",
                    published=published)
    nodes = [pub(1, date(2026, 8, 1), 56), pub(2, date(2026, 12, 1), 58), pub(3, None, 0), node(4)]
    out = content.latest_publications(nodes, limit=2)
    assert [p.number for p in out] == [58, 56]
    assert content.latest_publications(nodes, 5)[-1].published == date(2026, 1, 1)  # sans parution : date de modif.


def test_long_dates_in_french():
    from server.core.fr_dates import date_span, long_date
    assert long_date(date(2027, 2, 1)) == "lundi 1er février 2027"
    assert long_date(date(2026, 12, 20), with_weekday=False) == "20 décembre 2026"
    assert date_span(date(2027, 1, 9), date(2027, 1, 9)) == "le samedi 9 janvier 2027"


def test_store_caches_and_serves_stale_on_error():
    now, calls = [0.0], []

    def loader():
        calls.append(1)
        if len(calls) > 1:
            raise ConnectionError("down")
        return [node()]

    store = content.NodeStore(loader=loader, ttl=60, clock=lambda: now[0], retry=15)
    assert len(store.all()) == 1 and len(store.all()) == 1 and len(calls) == 1
    now[0] = 120
    assert len(store.all()) == 1 and len(calls) == 2  # Drupal en panne : dernière version servie
    now[0] = 125
    assert len(store.all()) == 1 and len(calls) == 2  # pas de nouvel essai avant le délai de reprise
    now[0] = 136
    store.all()
    assert len(calls) == 3
    with pytest.raises(ConnectionError):
        content.NodeStore(loader=lambda: (_ for _ in ()).throw(ConnectionError("x"))).all()
