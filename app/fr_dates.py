"""Dates en toutes lettres, en français (« samedi 9 janvier 2027 »), sans dépendre de la locale du système."""
from __future__ import annotations

from datetime import date

MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
          "septembre", "octobre", "novembre", "décembre")
WEEKDAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


def long_date(value: date, with_weekday: bool = True) -> str:
    day = "1er" if value.day == 1 else str(value.day)
    text = f"{day} {MONTHS[value.month - 1]} {value.year}"
    return f"{WEEKDAYS[value.weekday()]} {text}" if with_weekday else text


def date_span(start: date, end: date | None) -> str:
    """« le samedi 9 janvier 2027 » ou « du lundi 1er février 2027 au dimanche 28 février 2027 »."""
    if end is None or end == start:
        return f"le {long_date(start)}"
    return f"du {long_date(start)} au {long_date(end)}"
