"""Dates d'effet citées dans un texte (server.core.fr_dates.effective_dates), utilisées par compare_sources."""
from datetime import date

import pytest

from server.core.fr_dates import effective_dates


@pytest.mark.parametrize("text, expected", [
    ("le tarif passe à 20 euros, à compter du 1er janvier 2027.", [date(2027, 1, 1)]),
    ("Nouvelle grille, applicable au 5 janvier 2026.", [date(2026, 1, 5)]),
    ("Nouveaux tarifs de la cantine à partir de janvier 2026", [date(2026, 1, 1)]),
    ("Entre en vigueur le 15 Février 2027", [date(2027, 2, 15)]),
    ("À COMPTER DU 1er\njanvier 2027", [date(2027, 1, 1)]),
    ("Festival du 3 au 5 janvier 2027, place de la Mairie.", []),  # dates d'un événement
    ("Conseil municipal du 24 octobre 2026.", []),
    ("à compter du 31 février 2027", []),
    ("à partir du 1er mars 2026 et à compter du 1er mars 2026", [date(2026, 3, 1)]),
])
def test_effective_dates(text, expected):
    assert effective_dates(text) == expected
