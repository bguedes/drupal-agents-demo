"""Évaluation de la recherche (scripts/evaluer_recherche.py) : métriques et cohérence du jeu, sans serveur de modèles."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import evaluer_recherche as er

from server.core import config
from server.knowledge import index, nodes
from server.tools import search

NOTES = {"/actualite": 3, "/page-perimee": 1}


def test_metrics_of_a_perfect_ranking():
    assert er.metrics(["/actualite", "/page-perimee", "/autre"], NOTES) == {"recall": 1, "mrr": 1, "ndcg": 1}


def test_an_outdated_page_ranked_first_lowers_mrr_and_ndcg_but_not_recall():
    scores = er.metrics(["/page-perimee", "/autre", "/actualite"], NOTES)
    assert scores["recall"] == 1 and scores["mrr"] == pytest.approx(1 / 3)
    assert scores["ndcg"] == pytest.approx(2.5 / 3.6309, abs=1e-4)  # (1 + 3/2) / (3 + 1/log2(3))


def test_recall_counts_only_the_pages_that_answer():
    assert er.metrics(["/a"], {"/a": 3, "/b": 2, "/perimee": 1})["recall"] == 0.5


def test_nothing_relevant_found():
    assert er.metrics(["/autre"], NOTES) == {"recall": 0, "mrr": 0, "ndcg": 0}
    assert er.metrics([], NOTES) == {"recall": 0, "mrr": 0, "ndcg": 0}


def test_several_extracts_of_a_page_count_once():
    hits = [{"url": config.SITE_URL + path} for path in ("/a", "/a", "/b", "/a")]
    assert er.ranked_pages(hits, config.SITE_URL) == ["/a", "/b"]


def test_means():
    assert er.means([{"recall": 1, "ndcg": 0.5}, {"recall": 0, "ndcg": 1}]) == {"recall": 0.5, "ndcg": 0.75}


def test_unknown_id_is_refused():
    with pytest.raises(SystemExit, match="inconnue"):
        er.load_queries(["n-existe-pas"])


def test_reference_queries_match_the_site():
    """Une faute de frappe dans une adresse compterait comme une page manquée par la recherche."""
    queries = er.load_queries()
    assert len({q["id"] for q in queries}) == len(queries) == 20
    paths = {n.alias for n in nodes.all_nodes()}
    for q in queries:
        assert set(q["pages"]) <= paths, q["id"]
        assert set(q["pages"].values()) <= {1, 2, 3}, q["id"]
        assert max(q["pages"].values()) >= er.ANSWERS, q["id"]  # sinon le rappel n'est pas défini


def test_same_number_of_extracts_as_the_agents_tool(monkeypatch):
    seen = []
    monkeypatch.setattr(index, "search", lambda query, k, **_: seen.append(k) or [])
    search.search_site.invoke({"query": "piscine"})
    assert seen == [er.K]


def test_evaluation_runs_and_prints_the_missing_pages(monkeypatch, capsys):
    monkeypatch.setattr(index, "search", lambda query, k: [{"url": config.SITE_URL + "/autre", "score": 0.4}])
    scores = er.evaluate([{"id": "x", "requete": "q", "pages": {"/a": 3}}])
    assert scores == [{"recall": 0, "mrr": 0, "ndcg": 0}]
    assert "manque : /a" in capsys.readouterr().out
