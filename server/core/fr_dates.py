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


def _plain(text: str) -> str:
    """Minuscules sans accents, espaces simples : « 1er Février » -> « 1er fevrier »."""
    plain = unicodedata.normalize("NFKD", text.lower())
    return re.sub(r"\s+", " ", "".join(c for c in plain if not unicodedata.combining(c)))


DAY_MONTH = re.compile(r"\b(1er|\d{1,2}) (" + "|".join(_PLAIN_MONTHS) + r")(?: (20\d\d))?\b")


# Ce qui relie deux dates d'une même période : « au », « et le », « - », « à »
RANGE_LINK = re.compile(r" ?(?:au|et|-|a|jusqu'au)(?: le)? ?")


def cited_dates(text: str) -> set[date]:
    """Dates complètes citées dans un texte. Une date sans année prend celle de la date qui la suit, si les deux
    forment une période : « du 1er février au 31 mars 2026 » donne le 1er février et le 31 mars 2026 ; dans
    « le 14 juillet, puis le 3 mars 2027 », le 14 juillet reste sans année et n'est pas retenu."""
    plain = _plain(text)
    matches = list(DAY_MONTH.finditer(plain))
    found = set()
    for i, m in enumerate(matches):
        year = m.group(3)
        if not year and i + 1 < len(matches) and matches[i + 1].group(3) \
                and RANGE_LINK.fullmatch(plain[m.end():matches[i + 1].start()]):
            year = matches[i + 1].group(3)
        if not year:
            continue
        try:
            found.add(date(int(year), _PLAIN_MONTHS.index(m.group(2)) + 1,
                           1 if m.group(1) == "1er" else int(m.group(1))))
        except ValueError:
            continue
    return found


PERIOD = re.compile(
    r"\bdu (?:(?:" + "|".join(WEEKDAYS) + r") )?(1er|\d{1,2})(?: (" + "|".join(_PLAIN_MONTHS) + r"))?(?: (20\d\d))?"
    r" au (?:(?:" + "|".join(WEEKDAYS) + r") )?(1er|\d{1,2}) (" + "|".join(_PLAIN_MONTHS) + r") (20\d\d)\b")


def cited_periods(text: str) -> list[tuple[date, date]]:
    """Périodes « du 21 décembre 2026 au 4 janvier 2027 » d'un texte, bornes comprises. Le mois et l'année du début
    peuvent manquer : « du 21 au 27 décembre 2026 », « du 21 décembre au 4 janvier 2027 »."""
    found = []
    for day1, month1, year1, day2, month2, year2 in PERIOD.findall(_plain(text)):
        end_month = _PLAIN_MONTHS.index(month2) + 1
        start_month = _PLAIN_MONTHS.index(month1) + 1 if month1 else end_month
        start_year = int(year1) if year1 else int(year2) - (start_month > end_month)
        try:
            start = date(start_year, start_month, 1 if day1 == "1er" else int(day1))
            end = date(int(year2), end_month, 1 if day2 == "1er" else int(day2))
        except ValueError:
            continue
        if start <= end:
            found.append((start, end))
    return found


ISO_DATE = re.compile(r"\b(20\d\d)-(\d{2})-(\d{2})\b")


def iso_dates(text: str) -> set[date]:
    """Dates au format AAAA-MM-JJ, celui des résultats d'outils (« modifié le 2025-12-10 »)."""
    found = set()
    for year, month, day in ISO_DATE.findall(text):
        try:
            found.add(date(int(year), int(month), int(day)))
        except ValueError:
            continue
    return found


def without_dates(text: str) -> str:
    """Texte (sans accents, en minuscules) privé de ses dates complètes : pour repérer les années citées seules."""
    return DAY_MONTH.sub(" ", _plain(text))


def effective_dates(text: str) -> list[date]:
    """Dates d'effet citées dans un texte (« à compter du 1er janvier 2027 »), triées, sans doublon.
    Sans jour (« à partir de janvier 2026 »), le 1er du mois. Les dates d'un événement (« du 3 au 5 janvier »)
    ne sont pas des dates d'effet et ne sont pas retenues."""
    found = set()
    for day, month, year in EFFECTIVE_DATE.findall(_plain(text)):
        try:
            found.add(date(int(year), _PLAIN_MONTHS.index(month) + 1, 1 if day in ("", "1er") else int(day)))
        except ValueError:  # « 31 février »
            continue
    return sorted(found)
