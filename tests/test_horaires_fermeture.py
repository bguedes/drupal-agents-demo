"""Horaires et fermetures exceptionnelles. Constaté par l'évaluation (piscine-fermeture) avec Gemma 4 : « La piscine est
ouverte demain (samedi) de 9h à 13h », alors qu'une actualité annonce sa fermeture, et que ce jour était un mercredi."""
from datetime import date
from types import SimpleNamespace

import pytest

from server.agents import graph as G, guardrails as R
from server.core import config, fr_dates
from server.core.fr_dates import cited_periods
from server.knowledge import nodes
from server.tools import practical


def _hours(service, **args):
    return practical.get_opening_hours.invoke({"type": "tool_call", "id": "h1", "name": "get_opening_hours",
                                           "args": {"service": service, **args}})


@pytest.mark.parametrize("today, announced", [
    (date(2026, 12, 15), True),   # à venir : l'usager peut être concerné
    (date(2026, 12, 22), True),
    (date(2027, 1, 4), True),     # dernier jour
    (date(2027, 1, 5), False),    # terminée
])
def test_closure_news_comes_with_the_opening_hours(monkeypatch, today, announced):
    monkeypatch.setattr(config, "TODAY", today)
    message = _hours("piscine")
    assert "12h-14h et 17h-20h" in message.content  # les horaires habituels restent donnés
    assert ("4 janvier 2027" in message.content) is announced
    assert ("/actualites/fermeture-piscine-vidange" in message.content) is announced
    assert R.guardrails_of(message) == ([R.GUARDRAIL_NEWER] if announced else [])


@pytest.mark.parametrize("today, valid", [
    (date(2026, 12, 15), "OUVERT jusqu'au dimanche 20 décembre 2026, puis à partir du mardi 5 janvier 2027"),
    (date(2026, 12, 29), "(Piscine municipale des Tilleuls) : OUVERT à partir du mardi 5 janvier 2027"),
])
def test_the_closure_comes_before_the_usual_hours(monkeypatch, today, valid):
    """Essai réel du 29 décembre : horaires d'abord, l'assistant répondait « ouverte demain », puis « fermée »."""
    monkeypatch.setattr(config, "TODAY", today)
    closure, hours = (_hours("piscine").content.index(t) for t in ("FERMÉ du lundi 21 décembre 2026", "12h-14h"))
    assert closure < hours
    assert f"{valid}, aux horaires habituels : " in _hours("piscine").content


@pytest.mark.parametrize("text", ["La piscine sera fermée samedi.", "La piscine est fermée le 3 et le 10 mars 2027.",
                                  "La piscine sera fermée. Le festival a lieu du 3 au 5 mars 2027."])
def test_unclear_closure_dates_are_not_interpreted(text):
    page = next(n for n in nodes.all_nodes() if n.alias == "/sport/piscine")
    news = SimpleNamespace(title="Fermeture de la piscine", text=text, url="https://exemple.fr/actualites/fermeture")
    assert practical.closure_period(news) is None
    closure, hours = practical.closure_lines(page, [news], "9h-12h")
    assert text in closure and "FERMÉ du" not in closure and "OUVERT en dehors de cette fermeture" in hours


@pytest.mark.parametrize("day, closed", [
    ("2026-12-20", False), ("2026-12-21", True), ("2026-12-30", True), ("2027-01-04", True), ("2027-01-05", False),
])
def test_the_code_compares_the_requested_day_with_the_closure(monkeypatch, day, closed):
    """Essai réel : « fermée jusqu'au 4 janvier, elle ne sera donc pas ouverte le 6 janvier »."""
    monkeypatch.setattr(config, "TODAY", date(2026, 12, 15))
    message, asked = _hours("piscine", day=day), fr_dates.long_date(date.fromisoformat(day))
    assert (f"FERMÉ le {asked}" in message.content) is closed
    assert (f"pas de fermeture exceptionnelle le {asked}" in message.content) is not closed
    assert R.guardrails_of(message) == ([R.GUARDRAIL_NEWER] if closed else [])


def test_an_impossible_day_is_ignored(monkeypatch):
    monkeypatch.setattr(config, "TODAY", date(2026, 12, 22))
    assert _hours("piscine", day="2027-02-31").content == _hours("piscine").content


@pytest.mark.parametrize("text, expected", [
    ("du 21 décembre 2026 au 4 janvier 2027 inclus", [(date(2026, 12, 21), date(2027, 1, 4))]),
    ("du lundi 21 décembre au lundi 4 janvier 2027", [(date(2026, 12, 21), date(2027, 1, 4))]),
    ("du 1er au 7 février 2027", [(date(2027, 2, 1), date(2027, 2, 7))]),
    ("à partir du 5 janvier 2027", []),
    ("du 30 au 31 février 2027", []),
])
def test_cited_periods(text, expected):
    assert cited_periods(text) == expected


@pytest.mark.parametrize("service", ["mairie", "médiathèque", "conservatoire", "déchetterie"])
def test_other_services_get_no_closure(monkeypatch, service):
    monkeypatch.setattr(config, "TODAY", date(2026, 12, 22))
    message = _hours(service)
    assert "ferm" not in message.content.lower() and R.guardrails_of(message) == []


def test_agents_know_the_day_of_the_week():
    day = fr_dates.long_date(config.TODAY)  # « mardi 22 décembre 2026 »
    assert day.split()[0] in ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
    for prompt in (G.INFO_PROMPT, G.DEMARCHES_PROMPT, G.EDITORIAL_PROMPT):
        assert day in prompt
