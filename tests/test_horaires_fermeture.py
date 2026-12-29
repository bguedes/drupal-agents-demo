"""Horaires et fermetures exceptionnelles. Constaté par l'évaluation (piscine-fermeture) avec Gemma 4 : « La piscine est
ouverte demain (samedi) de 9h à 13h », alors qu'une actualité annonce sa fermeture, et que ce jour était un mercredi."""
from datetime import date

import pytest

from app import config, tools
from app import graph as G
from app import guardrails as R


def _hours(service):
    return tools.get_opening_hours.invoke({"type": "tool_call", "id": "h1", "name": "get_opening_hours",
                                           "args": {"service": service}})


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


@pytest.mark.parametrize("service", ["mairie", "médiathèque", "conservatoire", "déchetterie"])
def test_other_services_get_no_closure(monkeypatch, service):
    monkeypatch.setattr(config, "TODAY", date(2026, 12, 22))
    message = _hours(service)
    assert "Fermeture" not in message.content and R.guardrails_of(message) == []


def test_agents_know_the_day_of_the_week():
    day = tools.long_date(config.TODAY)  # « mardi 22 décembre 2026 »
    assert day.split()[0] in ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
    for prompt in (G.INFO_PROMPT, G.DEMARCHES_PROMPT, G.EDITORIAL_PROMPT):
        assert day in prompt
