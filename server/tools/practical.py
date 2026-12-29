"""Outils de la vie pratique : agenda de la ville et horaires des services, avec les fermetures exceptionnelles."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from langchain_core.tools import tool

from ..core import config, tracing
from ..core.fr_dates import cited_dates, cited_periods, date_span, long_date
from ..core.guardrail_names import GUARDRAIL_NEWER, NEWER_NEWS
from ..knowledge import content
from ..knowledge.drupal_client import Node
from ..knowledge.nodes import all_nodes, plain
from . import schemas as S
from .related_news import tags_of

MAX_AGENDA_ITEMS = 15


@tool(args_schema=S.AgendaArgs)
def get_agenda(start_date: str = "", end_date: str = "", category: str = "") -> str:
    """AGENDA de la ville : événements à venir ou en cours (concerts, cérémonies, conseils municipaux,
    expositions...), avec date, lieu et URL. À utiliser pour « que se passe-t-il ce week-end ? »,
    « quand a lieu le prochain conseil municipal ? ». Ne PAS l'utiliser pour les horaires d'un service
    (get_opening_hours), ni pour une démarche ou une actualité (search_site).
    - start_date / end_date : dates AAAA-MM-JJ (par défaut : à partir d'aujourd'hui, sans limite) ;
    - category : mot de la catégorie ou du titre (ex. "concert", "conseil municipal")."""
    try:
        start = datetime.strptime(start_date, "%Y-%m-%d").date() if start_date else content.reference_date()
        end = datetime.strptime(end_date, "%Y-%m-%d").date() if end_date else None
    except ValueError:
        return "Date invalide : utilisez le format AAAA-MM-JJ."
    events = content.events_between(all_nodes(), start, end)
    if category:
        q = plain(category)
        events = [n for n in events if q in plain(n.category) or q in plain(n.title)
                  or any(q in plain(t) for t in n.tags)]
    if not events:
        return ("Aucun événement trouvé dans l'agenda pour ces critères (l'agenda ne contient que les événements "
                "à venir ou en cours). Pour une information hors agenda, utilisez search_site.")
    lines = [f"- {n.title} : {date_span(n.date_start, n.date_end)}"
             + (f", {n.place}" if n.place else "") + f" ({n.category or 'agenda'}) [source : {n.url}]"
             for n in events[:MAX_AGENDA_ITEMS]]
    return "\n".join(lines)


CLOSURE = re.compile(r"\bferme(?:e|s|es|ture|tures)?\b")


def closures(page: Node) -> list[Node]:
    """Actualités plus récentes que la page qui annoncent une fermeture du même service (une étiquette commune),
    en cours ou à venir : une fermeture dont toutes les dates sont passées n'intéresse plus l'usager."""
    found = []
    for n in all_nodes():
        if n.bundle == "article" and n.changed > page.changed and tags_of(n) & tags_of(page) and CLOSURE.search(plain(n.title)):
            dates = cited_dates(n.text)
            if not dates or max(dates) >= config.TODAY:
                found.append(n)
    return found


def closure_period(news: Node) -> tuple[date, date] | None:
    """Premier et dernier jour de la fermeture annoncée. None si l'actualité ne donne pas une période unique et lisible
    (« fermée samedi ») : ses dates ne sont alors pas interprétées."""
    periods = {p for sentence in re.split(r"(?<=[.!?])\s+", news.text) if CLOSURE.search(plain(sentence))
               for p in cited_periods(sentence)}
    return periods.pop() if len(periods) == 1 else None


def closure_lines(page: Node, news: list[Node], hours: str) -> list[str]:
    """Les fermetures, puis les horaires habituels avec les jours où ils s'appliquent. Les fermetures passent en premier :
    placées après les horaires, Gemma 4 répondait « ouverte demain de 10h à 19h » puis « cependant, elle est fermée »."""
    lines, name = [], f"{page.service} ({page.title})"
    for n in news:
        period = closure_period(n)
        closed = f"FERMÉ {date_span(*period)} inclus" if period else "FERMETURE EXCEPTIONNELLE annoncée"
        lines.append(f"- {name} : {closed}. {n.title}. {n.text} [source : {n.url}]")
    when = "en dehors de cette fermeture"
    if len(news) > 1:
        when = "en dehors de ces fermetures"
    elif period := closure_period(news[0]):
        when = f"à partir du {long_date(period[1] + timedelta(days=1))}"
        if config.TODAY < period[0]:
            when = f"jusqu'au {long_date(period[0] - timedelta(days=1))}, puis {when}"
    return lines + [f"- {name} : OUVERT {when}, aux horaires habituels : {hours}"]


@tool(args_schema=S.OpeningHoursArgs, response_format="content_and_artifact")
def get_opening_hours(service: str, day: str = "") -> tuple[str, dict]:
    """Donne les horaires d'ouverture d'un service municipal (mairie, état civil, piscine,
    médiathèque, déchetterie, CCAS, urbanisme...). Si l'usager parle d'un jour précis (« demain », « samedi »,
    « le 6 janvier »), donne ce jour dans day : l'outil indique si une fermeture exceptionnelle le concerne."""
    q = plain(service)
    rows = [n for n in all_nodes() if n.horaires and (q in plain(n.service) or q in plain(n.title)
                                                   or any(q in plain(t) for t in n.tags))]
    if not rows:
        rows = [n for n in all_nodes() if n.horaires]
        return "Service non trouvé. Services disponibles : " + ", ".join(sorted({n.service for n in rows})), {}
    try:
        asked = date.fromisoformat(day) if day else None
    except ValueError:  # « 2027-02-31 » : comme sans date
        asked = None
    lines, news = [f"Jour demandé : {long_date(asked)}."] if asked else [], {}
    for n in rows:
        hours = f"{n.horaires} [source : {n.url}, mise à jour le {n.changed}]"
        # Harness : une fermeture exceptionnelle est annoncée par une actualité, pas dans le champ horaires de la page.
        # Le code compare le jour demandé aux dates de fermeture : le modèle s'y trompe (« fermée le 6 janvier »).
        found = closures(n)
        periods = {c.url: closure_period(c) for c in found}
        closed = [c for c in found if not asked or not (p := periods[c.url]) or p[0] <= asked <= p[1]]
        if not closed:
            note = f"pas de fermeture exceptionnelle le {long_date(asked)}, horaires habituels : " if found else ""
            lines.append(f"- {n.service} ({n.title}) : {note}{hours}")
            continue
        news.update((c.url, c) for c in closed)
        if asked and any(periods[c.url] for c in closed):
            lines.append(f"- {n.service} ({n.title}) : FERMÉ le {long_date(asked)}.")
        lines += closure_lines(n, closed, hours)
    if news:
        tracing.record_guardrail(GUARDRAIL_NEWER, [n.url for n in rows], list(news),
                                 "fermeture annoncée par une actualité, ajoutée aux horaires")
    return "\n".join(lines), {NEWER_NEWS: list(news)}
