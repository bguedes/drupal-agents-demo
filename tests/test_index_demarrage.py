"""Indexation au démarrage : message clair quand le serveur de modèles ou Drupal est injoignable."""
import httpx
import openai
import pytest

from server.knowledge import index
from server.knowledge.vector_store import make_store


@pytest.fixture
def empty_store(monkeypatch):
    store = make_store("")
    monkeypatch.setattr(index, "store", lambda: store)
    return store


def _fail(monkeypatch, exc):
    def build():
        raise exc
    monkeypatch.setattr(index, "build_index", build)


def _model_server_down():
    return openai.APIConnectionError.__new__(openai.APIConnectionError)


def test_serveur_de_modeles_injoignable_sans_index(monkeypatch, capsys, empty_store):
    _fail(monkeypatch, _model_server_down())
    assert index.main([]) == 1
    out = capsys.readouterr().out
    assert index.config.LLM_BASE_URL in out and "LM Studio" in out
    assert "à la première question" in out


def test_index_precedent_conserve(monkeypatch, capsys, empty_store):
    monkeypatch.setattr(empty_store, "stored_key", index._index_key)
    _fail(monkeypatch, _model_server_down())
    assert index.main([]) == 1
    out = capsys.readouterr().out
    assert "./run.sh reindex" in out and "première question" not in out


def test_drupal_injoignable(monkeypatch, capsys, empty_store):
    _fail(monkeypatch, httpx.ConnectError("refusé"))
    assert index.main([]) == 1
    assert "Drupal injoignable" in capsys.readouterr().out
