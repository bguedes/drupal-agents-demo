"""Dates en toutes lettres, en français (« samedi 9 janvier 2027 »), sans dépendre de la locale du système."""
from __future__ import annotations

import re
import unicodedata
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


# Expressions qui introduisent la date d'effet d'un changement (texte sans accents, en minuscules) :
# « à compter du 1er janvier 2027 », « applicable au 5 janvier 2026 », « à partir de janvier 2026 »
_PLAIN_MONTHS = ("janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout",
                 "septembre", "octobre", "novembre", "decembre")
EFFECTIVE_DATE = re.compile(
    r"\b(?:a compter du|a compter de|a partir du|a partir de|applicables? (?:au|le|des le|a partir du)|"
    r"en vigueur (?:au|le|des le|a partir du)|entre(?:ra)? en vigueur le|des le)\s+"
    r"(1er|\d{1,2})?\s*(" + "|".join(_PLAIN_MONTHS) + r")\s+(20\d\d)\b")


def effective_dates(text: str) -> list[date]:
    """Dates d'effet citées dans un texte (« à compter du 1er janvier 2027 »), triées, sans doublon.
    Sans jour (« à partir de janvier 2026 »), le 1er du mois. Les dates d'un événement (« du 3 au 5 janvier »)
    ne sont pas des dates d'effet et ne sont pas retenues."""
    plain = unicodedata.normalize("NFKD", text.lower())
    plain = re.sub(r"\s+", " ", "".join(c for c in plain if not unicodedata.combining(c)))
    found = set()
    for day, month, year in EFFECTIVE_DATE.findall(plain):
        try:
            found.add(date(int(year), _PLAIN_MONTHS.index(month) + 1, 1 if day in ("", "1er") else int(day)))
        except ValueError:  # « 31 février »
            continue
    return sorted(found)
