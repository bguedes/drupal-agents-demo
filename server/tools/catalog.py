"""Outils appelables par les agents (tool calling).

Les arguments de chaque outil sont décrits et validés par un schéma Pydantic (server/tool_schemas.py)."""
from __future__ import annotations

import logging
import os
import re
import threading
import unicodedata
from datetime import date, datetime, timedelta
from functools import lru_cache
from urllib.parse import urlsplit

from langchain_core.tools import tool
from pydantic import TypeAdapter, ValidationError

from ..core import config, tracing
from ..core.fr_dates import cited_dates, cited_periods, date_span, effective_dates, long_date
from ..core.guardrail_names import GUARDRAIL_NEWER, NEWER_NEWS
from ..core.schemas import Demande
from ..knowledge import content, index
from ..knowledge.drupal_client import Node, load_nodes
from . import schemas as S

log = logging.getLogger("valmont.tools")


@lru_cache
def _nodes() -> tuple[Node, ...]:
    return tuple(load_nodes())


def refresh() -> int:
    """Relit les contenus Drupal et reconstruit l'index : à appeler après une modification dans le back-office
    (sinon les outils qui lisent les métadonnées gardent l'ancienne liste en cache). Renvoie le nombre d'extraits."""
    _nodes.cache_clear()
    return index.build_index()


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def _find_node(ref: str) -> Node | None:
    """Retrouve un contenu par URL, alias, nid ou titre approché."""
    ref_n = _norm(ref.strip())
    for n in _nodes():
        if ref_n in (_norm(n.url), _norm(n.url.replace(config.SITE_URL, "")), str(n.nid)):
            return n
    words = set(re.findall(r"\w{3,}", ref_n))
    best, best_score = None, 0
    for n in _nodes():
        score = len(words & set(re.findall(r"\w{3,}", _norm(n.title))))
        if score > best_score:
            best, best_score = n, score
    return best


def known_urls() -> set[str]:
    return {n.url.rstrip("/") for n in _nodes()} | {config.SITE_URL.rstrip("/")}


def _url_path(url: str) -> str:
    return urlsplit(url).path.rstrip("/")


def repair_links(text: str) -> tuple[str, list[str]]:
    """Répare les liens abîmés par le modèle : une URL inconnue dont le chemin (« /faq/delai-passeport »)
    correspond à une seule page réelle du site est remplacée par l'URL de cette page. Le reste est laissé à
    sanitize_links, qui retire les liens inconnus. Constaté avec Gemma 4 sur une liste de 21 contenus :
    « localhost:8081 » recopié en « localhost:801 » à partir de la 3e ligne, 23 liens perdus."""
    by_path: dict[str, list[str]] = {}
    for url in known_urls():
        if path := _url_path(url):
            by_path.setdefault(path, []).append(url)
    allowed, repaired = known_urls(), []

    def fix(m):
        url = m.group(0).rstrip(".,;:!?»")
        if url.rstrip("/") in allowed:
            return m.group(0)
        candidates = by_path.get(_url_path(url), [])
        if len(candidates) != 1:
            return m.group(0)
        repaired.append(f"{url} -> {candidates[0]}")
        return candidates[0] + m.group(0)[len(url):]

    # « ` » et « * » exclus : marques Markdown autour de l'URL (`http://...`, **http://...**)
    return re.sub(r"https?://[^\s<>\]()`*]+", fix, text), repaired


def sanitize_links(text: str) -> tuple[str, list[str]]:
    """Retire les liens inventés par le modèle : seuls les liens vers des contenus réels du site sont gardés.
    Un lien Markdown inconnu devient son libellé ; une URL nue inconnue est supprimée."""
    allowed, removed = known_urls(), []

    def md(m):
        url = m.group(2).strip()
        if url.rstrip("/") in allowed:
            return m.group(0)
        removed.append(url)
        return m.group(1)

    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", md, text)

    def bare(m):
        url = m.group(0).rstrip(".,;:!?»)")
        if url.rstrip("/") in allowed:
            return m.group(0)
        removed.append(url)
        return m.group(0)[len(url):]

    # URL nue, y compris entre parenthèses simples « Titre (http://...) » ; seule la cible d'un lien Markdown
    # « ](http://...) », déjà vérifiée, est ignorée. Constaté avec Gemma 4 : « (http://localhost:8/seniors/navette) »
    # « ` » et « * » ne font pas partie de l'URL : ce sont des marques Markdown (`http://...`, **http://...**)
    text = re.sub(r"(?<!\]\()https?://[^\s<>\]`*]+", bare, text)
    if removed:
        text = re.sub(r"(?<!`)``(?!`)|(?<!\*)\*{4}(?!\*)", "", text)  # marques vidées par une URL retirée
        text = re.sub(r" ?\(\s*\)", "", text)  # parenthèses vidées par une URL retirée
    return text, removed


# Numéro de téléphone français : « 01 30 00 00 00 », « 01.30.00.00.00 », « 0130000000 », ou tronqué (« 01 30 00 00 »)
PHONE = re.compile(r"(?<![\d.,])0[1-9](?:[ .-]?\d{2}){3,4}(?![\d,])")
PHONE_REMOVED = "(numéro non vérifié retiré : voir la page Contact du site)"
SWITCHBOARD = "0130000000"  # accueil de la mairie, qui oriente vers tous les services


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def known_phones() -> dict[str, str]:
    """Numéros de téléphone présents dans les contenus du site : chiffres -> forme affichée sur le site."""
    return {_digits(m.group(0)): m.group(0) for n in _nodes() for m in PHONE.finditer(n.text)
            if len(_digits(m.group(0))) == 10}


def sanitize_phones(text: str) -> tuple[str, list[str]]:
    """Vérifie chaque numéro de téléphone de la réponse contre ceux du site. Un numéro tronqué qui ne peut
    correspondre qu'à un seul numéro du site est complété ; s'il peut en désigner plusieurs, dont l'accueil de la
    mairie, c'est l'accueil qui est donné, en le disant. Un numéro inconnu est retiré. Constaté avec Gemma 4 :
    « contactez la mairie au 01 30 00 00 » au lieu de 01 30 00 00 00."""
    known, changes = known_phones(), []

    def check(m):
        found = _digits(m.group(0))
        if found in known:
            return m.group(0)
        candidates = [d for d in known if d.startswith(found)]
        if len(candidates) == 1:
            replacement = known[candidates[0]]
        elif SWITCHBOARD in candidates:
            named = "mairie" in text[max(0, m.start() - 40):m.start()].lower()
            replacement = known[SWITCHBOARD] + ("" if named else " (accueil de la mairie)")
        else:
            replacement = PHONE_REMOVED
        changes.append(f"{m.group(0)} -> {replacement}")
        return replacement

    return PHONE.sub(check, text), changes


def _fmt_hit(h: dict) -> str:
    return (f"[{index.TYPE_LABELS.get(h['bundle'], h['bundle'])} | mise à jour le {h['changed']} | {h['url']}]\n"
            f"{h['text']}")


# ---------- Outils de l'assistant citoyen ----------

def _bundle(content_type: str) -> str | None:
    """Type Drupal à filtrer ; « all » = pas de filtre. Les variantes sont déjà ramenées aux valeurs du schéma."""
    return None if content_type == "all" else content_type


RELATED_MIN_TAGS = 2   # étiquettes communes pour qu'une actualité porte sur le même sujet qu'une page
RELATED_TEXT_CHARS = 900
MAX_NEWER_NEWS = 2     # au plus, dans l'ordre des pages trouvées : ne pas noyer les résultats


def _tags(n: Node) -> set[str]:
    return {_norm(t) for t in n.tags}


def newer_news(hits: list[dict]) -> list[tuple[str, Node]]:
    """Actualités plus récentes qu'une page trouvée et sur le même sujet (au moins RELATED_MIN_TAGS étiquettes de
    taxonomie communes), absentes des résultats : (url de la page, actualité). Une page de démarche n'est pas
    toujours mise à jour quand une actualité annonce un changement (nouveaux tarifs...) ; sans ce complément, la
    recherche vectorielle peut classer la page, longue et détaillée, loin devant l'actualité, courte."""
    nodes = {n.url: n for n in _nodes()}
    seen = {h["url"] for h in hits}
    found = []
    for h in hits:
        page = nodes.get(h["url"])
        if h["bundle"] != "page" or page is None:
            continue
        for n in _nodes():
            if (n.bundle == "article" and n.url not in seen and n.changed > page.changed
                    and len(_tags(n) & _tags(page)) >= RELATED_MIN_TAGS):
                seen.add(n.url)
                found.append((page.url, n))
    return found[:MAX_NEWER_NEWS]


def _fmt_news(n: Node) -> str:
    return (f"[Actualité plus récente sur le même sujet | mise à jour le {n.changed.isoformat()} | {n.url}]\n"
            f"{n.title}\n{n.text[:RELATED_TEXT_CHARS]}")


@tool(args_schema=S.SearchSiteArgs, response_format="content_and_artifact")
def search_site(query: str, content_type: str = "all", service: str = "", updated_after: str = "") -> tuple[str, dict]:
    """OUTIL PRINCIPAL. Recherche dans le texte de tous les contenus du site (pages démarches, actualités, FAQ,
    événements de l'agenda, magazine municipal) :
    tarifs, conditions, pièces à fournir, délais, procédures, actualités. Retourne les extraits les plus pertinents,
    avec leur URL et leur date de mise à jour. Utiliser une question en langage naturel, sans filtre en général.
    Filtres optionnels, seulement si l'usager les demande explicitement :
    - content_type : "page" (démarches), "article" (actualités), "faq", "evenement" (agenda),
      "publication" (magazine) ou "all" (défaut) ;
    - service : nom d'un service municipal (les contenus sans service restent inclus) ;
    - updated_after : date AAAA-MM-JJ, pour ne garder que les contenus mis à jour depuis."""
    filters = {"bundle": _bundle(content_type), "service": service or None, "updated_after": updated_after or None}
    hits = index.search(query, k=6, **filters)
    note = ""
    if not hits and any(filters.values()):  # filtre trop strict (ex. libellé de service inexact) : on l'élargit
        hits = index.search(query, k=6)
        note = "(Aucun résultat avec ces filtres : résultats sans filtre.)\n\n"
    # Harness : chaque page trouvée est suivie des actualités plus récentes sur le même sujet (taxonomie Drupal)
    news = newer_news(hits)
    blocks, placed = [], set()
    for h in hits:
        blocks.append(_fmt_hit(h))
        if h["url"] not in placed:  # après le premier extrait de la page seulement
            placed.add(h["url"])
            blocks.extend(_fmt_news(n) for page_url, n in news if page_url == h["url"])
    if news:
        tracing.record_guardrail(GUARDRAIL_NEWER, [h["url"] for h in hits], [n.url for _, n in news],
                                 "actualités plus récentes sur le même sujet, ajoutées aux résultats")
    return note + ("\n\n".join(blocks) or "Aucun contenu trouvé."), {NEWER_NEWS: [n.url for _, n in news]}


QUERYABLE_FIELDS = ("titre", "url", "type", "service", "horaires", "tags", "mise_a_jour", "meta_description", "resume",
                    "date_evenement", "lieu")


def _field(n: Node, name: str) -> str:
    return {
        "titre": n.title, "url": n.url, "type": index.TYPE_LABELS.get(n.bundle, n.bundle), "service": n.service,
        "horaires": n.horaires, "tags": ", ".join(n.tags), "mise_a_jour": n.changed.isoformat(),
        "meta_description": n.meta_description or "", "resume": n.text[:300].replace("\n", " "),
        "date_evenement": date_span(n.date_start, n.date_end) if n.date_start else "", "lieu": n.place,
    }.get(name, "")


@tool(args_schema=S.QueryContentArgs)
def query_content(content_type: str = "all", service: str = "", tag: str = "", title_contains: str = "",
                  updated_before: str = "", updated_after: str = "", fields: str = "titre,url,mise_a_jour") -> str:
    """INVENTAIRE uniquement : liste des contenus selon leurs métadonnées (comme une vue Drupal), par exemple
    « les actualités depuis octobre » ou « les pages du service Éducation ». Ne lit PAS le texte des contenus :
    pour un tarif, une condition ou un délai, utiliser search_site.
    Filtres optionnels (combinables, à utiliser avec parcimonie) :
    - content_type : "page", "article", "faq", "evenement", "publication" ou "all" ;
    - service : nom du service municipal (seules les pages démarches ont un service) ;
    - tag : mot-clé (ex. "tarifs", "travaux") ;
    - title_contains : mot présent dans le titre ;
    - updated_before / updated_after : dates AAAA-MM-JJ.
    fields : champs à renvoyer, séparés par des virgules, parmi
    titre, url, type, service, horaires, tags, mise_a_jour, meta_description, resume, date_evenement, lieu."""
    bundle = _bundle(content_type)
    wanted = [f.strip() for f in fields.split(",") if f.strip() in QUERYABLE_FIELDS] or ["titre", "url", "mise_a_jour"]
    rows = []
    for n in _nodes():
        if bundle and n.bundle != bundle:
            continue
        if service and _norm(service) not in _norm(n.service):
            continue
        if tag and not any(_norm(tag) in _norm(t) for t in n.tags):
            continue
        if title_contains and _norm(title_contains) not in _norm(n.title):
            continue
        if updated_before and n.changed.isoformat() >= updated_before:
            continue
        if updated_after and n.changed.isoformat() < updated_after:
            continue
        rows.append(n)
    if not rows:
        services = ", ".join(sorted({n.service for n in _nodes() if n.service}))
        return ("Aucun contenu ne correspond à ces filtres (ils sont peut-être trop restrictifs : seules les pages "
                f"démarches ont un service). Services existants : {services}. "
                "Pour une question sur le contenu (tarif, condition, délai), utilisez search_site.")
    rows.sort(key=lambda n: n.changed, reverse=True)
    lines = [" | ".join(f"{f} : {_field(n, f)}" for f in wanted) for n in rows[:30]]
    more = f"\n({len(rows) - 30} autres résultats non affichés)" if len(rows) > 30 else ""
    return f"{len(rows)} contenu(s) :\n- " + "\n- ".join(lines) + more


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
    events = content.events_between(_nodes(), start, end)
    if category:
        q = _norm(category)
        events = [n for n in events if q in _norm(n.category) or q in _norm(n.title)
                  or any(q in _norm(t) for t in n.tags)]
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
    for n in _nodes():
        if n.bundle == "article" and n.changed > page.changed and _tags(n) & _tags(page) and CLOSURE.search(_norm(n.title)):
            dates = cited_dates(n.text)
            if not dates or max(dates) >= config.TODAY:
                found.append(n)
    return found


def closure_period(news: Node) -> tuple[date, date] | None:
    """Premier et dernier jour de la fermeture annoncée. None si l'actualité ne donne pas une période unique et lisible
    (« fermée samedi ») : ses dates ne sont alors pas interprétées."""
    periods = {p for sentence in re.split(r"(?<=[.!?])\s+", news.text) if CLOSURE.search(_norm(sentence))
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
    q = _norm(service)
    rows = [n for n in _nodes() if n.horaires and (q in _norm(n.service) or q in _norm(n.title)
                                                   or any(q in _norm(t) for t in n.tags))]
    if not rows:
        rows = [n for n in _nodes() if n.horaires]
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


# ---------- Outils de l'agent démarches (simule un CRM type Salesforce Service Cloud) ----------

# Plusieurs tours peuvent tourner en parallèle (API) : lecture, numérotation et écriture du CRM sous verrou
_crm_lock = threading.Lock()


_demandes = TypeAdapter(list[Demande])


class CrmFileError(RuntimeError):
    """Le fichier du CRM ne respecte plus le format attendu : on s'arrête au lieu de l'écraser."""


def load_crm() -> list[Demande]:
    """Demandes du CRM, chacune validée par le modèle Demande."""
    path = config.CRM_FILE
    if not path.exists():  # premier lancement : on part de l'historique fictif
        path = config.DATA_DIR / "seed" / "crm_demandes.json"
        if not path.exists():
            return []
    try:
        return _demandes.validate_json(path.read_bytes())
    except ValidationError as exc:
        log.error("Fichier CRM invalide (%s) : %s", path, exc)
        raise CrmFileError(f"Fichier CRM invalide : {path}") from exc


@tool(args_schema=S.CreateRequestArgs)
def create_request(category: str, description: str, citizen_name: str, citizen_email: str) -> str:
    """Crée une demande citoyenne dans le CRM de la ville et renvoie son numéro de suivi.
    N'appeler qu'après avoir obtenu le nom et l'adresse e-mail de l'usager. Les arguments (catégorie parmi une
    liste fermée, e-mail valide) sont vérifiés par le schéma avant l'appel."""
    delai = "24 heures" if any(w in _norm(description) for w in ("danger", "urgent", "securite")) else "15 jours"
    with _crm_lock:
        demandes = load_crm()
        numero = f"VLM-{config.TODAY.year}-{len(demandes) + 1:04d}"
        demandes.append(Demande(numero=numero, categorie=category, description=description, nom=citizen_name,
                                email=citizen_email, statut="Nouvelle",
                                cree_le=datetime.now().replace(microsecond=0), delai_cible=delai))
        config.CRM_FILE.parent.mkdir(parents=True, exist_ok=True)
        # Écriture atomique : un fichier à moitié écrit ne doit jamais être relu
        tmp = config.CRM_FILE.with_suffix(".tmp")
        tmp.write_bytes(_demandes.dump_json(demandes, indent=2))
        os.replace(tmp, config.CRM_FILE)
    return f"Demande créée : numéro {numero}, catégorie {category}, délai de traitement cible {delai}."


@tool(args_schema=S.RequestStatusArgs)
def get_request_status(request_number: str) -> str:
    """Donne le statut d'une demande citoyenne à partir de son numéro (ex. VLM-2026-0001)."""
    for d in load_crm():
        if d.numero == request_number:  # déjà normalisé par le schéma (majuscules, sans espaces)
            return (f"Demande {d.numero} ({d.categorie}) : statut « {d.statut} », "
                    f"créée le {d.cree_le.date().isoformat()}, délai cible {d.delai_cible}.")
    return "Aucune demande trouvée avec ce numéro."


# ---------- Outils du copilote éditorial ----------

@tool(args_schema=S.StaleContentArgs)
def list_stale_content(months: int | None = None) -> str:
    """Liste les contenus du site non mis à jour depuis plus de `months` mois (par défaut, le seuil de la
    politique éditoriale), puis, dans une section à part, les contenus sans meta description (SEO)."""
    months = months or config.STALE_MONTHS
    stale, no_meta = [], []
    for n in sorted(_nodes(), key=lambda n: n.changed):
        label = f"- {n.title} ({index.TYPE_LABELS[n.bundle]}, {n.url}"
        if (age := (config.TODAY - n.changed).days // 30) >= months:
            stale.append(f"{label}, modifié le {n.changed}) : {age} mois")
        if n.meta_description is not None and not n.meta_description.strip():
            no_meta.append(f"{label})")
    # Deux sections séparées par le code : avec une seule liste mêlant les deux constats, Gemma 4 présentait les
    # contenus sans meta description comme « non mis à jour depuis plus de 24 mois mais absents de la liste »
    origin = "demandé" if months != config.STALE_MONTHS else "politique éditoriale du site"
    return (f"Seuil d'ancienneté appliqué : {months} mois ({origin}).\n\n"
            f"1. Contenus non mis à jour depuis plus de {months} mois ({len(stale)}) :\n"
            + ("\n".join(stale) or "Aucun.")
            + f"\n\n2. Contenus sans meta description, quelle que soit leur date de mise à jour ({len(no_meta)}) :\n"
            + ("\n".join(no_meta) or "Aucun.")
            + "\n\nLa section 2 ne dépend pas du seuil : ne la présente pas comme une liste de contenus anciens.")


@tool(args_schema=S.CompareSourcesArgs)
def compare_sources(topic: str) -> str:
    """Rassemble tout ce que le site dit sur un sujet (tarifs, horaires, délais...), regroupé par contenu
    et trié du plus récent au plus ancien, pour repérer les informations contradictoires. Un sujet par appel ;
    un sujet double (« tarifs du conservatoire et de la carte résident ») est traité comme deux sujets."""
    subjects = _split_subjects(topic)
    if len(subjects) == 1:
        return _compare_one(topic)
    return (f"Sujets distincts, comparés séparément : {' ; '.join(subjects)}. "
            "Ne compare pas les contenus d'un sujet à ceux de l'autre.\n\n"
            + "\n\n".join(f"## Sujet {i} : {s}\n{_compare_one(s)}" for i, s in enumerate(subjects, 1)))


def _split_subjects(topic: str) -> list[str]:
    """« tarifs du conservatoire et de la carte résident » -> [« tarifs du conservatoire »,
    « tarifs de la carte résident »] : le modèle mélangeait les deux sujets dans un seul appel. Seulement si
    chaque partie a ses propres mots caractéristiques : « horaires et tarifs de la piscine » reste un sujet."""
    parts = [p.strip() for p in re.split(r"\s+et\s+", topic) if p.strip()]
    if len(parts) < 2 or not all(_topic_words(p) for p in parts):
        return [topic]
    head = parts[0].split()[0]
    if _norm(head) not in GENERIC_TOPIC_WORDS:
        return parts
    # le mot générique du début (« tarifs ») vaut pour chaque sujet : « de la carte résident » -> « tarifs de la... »
    return [parts[0]] + [p if p.split()[0].lower() not in ("de", "du", "des", "d'") and not p.startswith("d'")
                         else f"{head} {p}" for p in parts[1:]]


def _compare_one(topic: str) -> str:
    hits = index.search(topic, k=8)
    by_node: dict[int, list[dict]] = {}
    for h in hits:
        by_node.setdefault(h["nid"], []).append(h)
    groups = sorted(_on_topic(topic, list(by_node.values())), key=lambda hs: hs[0]["changed"], reverse=True)
    if not groups:
        return "Aucun contenu trouvé."
    out = [_chronology(topic, groups, len(by_node) - len(groups))]
    for hs in groups:
        h = hs[0]
        out.append(f"### {h['title']} ({index.TYPE_LABELS[h['bundle']]}, modifié le {h['changed']}, {h['url']})\n"
                   + "\n".join(x["text"].split("\n", 1)[-1] for x in hs))
    return "\n\n".join(out)


# Mots d'un sujet qui ne disent pas de quoi il s'agit : « tarifs de la cantine » se reconnaît à « cantine »
GENERIC_TOPIC_WORDS = {
    "tarif", "tarifs", "prix", "cout", "couts", "montant", "montants", "horaire", "horaires", "delai", "delais",
    "date", "dates", "coherence", "information", "informations", "site", "page", "pages", "contenu", "contenus",
    "ville", "valmont", "seine", "nouveau", "nouveaux", "nouvelle", "nouvelles", "entre", "avec", "pour", "dans",
    "sont", "tous", "toutes"}
# Écart de score sémantique (bge-m3) en deçà duquel un contenu traite du même sujet que le meilleur résultat :
# mesuré sur la démo, les contenus du sujet sont à 0,70-0,78, les contenus voisins mais hors sujet à 0,53-0,60
SAME_TOPIC_MARGIN = 0.08


def _topic_words(topic: str) -> list[str]:
    """Mots qui caractérisent le sujet, sans accents ni marque du pluriel (« médiathèques » -> « mediatheque »)."""
    words = re.findall(r"[a-z0-9]+", _norm(topic))
    return [w.rstrip("sx") if len(w) > 4 else w for w in words if len(w) >= 4 and w not in GENERIC_TOPIC_WORDS]


def _on_topic(topic: str, groups: list[list[dict]]) -> list[list[dict]]:
    """Contenus qui traitent vraiment du sujet, parmi les résultats de la recherche (un groupe d'extraits par
    contenu). Un contenu est gardé s'il cite tous les mots caractéristiques du sujet (titre ou extraits), ou si son score
    sémantique est proche du meilleur : une page « Restauration scolaire » reste dans le sujet « cantine » même
    sans le mot. Le reste (piscine ou carte résident pour « tarifs de la cantine ») est écarté : le modèle
    mélangeait ces contenus voisins avec ceux à comparer."""
    if not groups:
        return []
    words = _topic_words(topic)
    best = max(h["score"] for hs in groups for h in hs)
    kept = []
    for hs in groups:
        text = _norm(" ".join([hs[0]["title"], *(h["text"] for h in hs)]))
        if (words and all(w in text for w in words)) or max(h["score"] for h in hs) >= best - SAME_TOPIC_MARGIN:
            kept.append(hs)
    return kept


def _chronology(topic: str, groups: list[list[dict]], dropped: int) -> str:
    """Constat calculé par le code, en tête du résultat : combien de contenus traitent du sujet, dans l'ordre
    chronologique. Le modèle n'a plus à comparer les dates (Qwen désignait la page de 2024 comme la plus récente).
    Le constat ne désigne pas de contenu de référence : le plus récent peut parler d'autre chose (un concert du
    conservatoire, pour le sujet « tarifs du conservatoire »)."""
    upcoming = []

    def label(hs):
        h = hs[0]
        text = f"« {h['title']} » ({index.TYPE_LABELS[h['bundle']]}, modifié le {h['changed']})"
        dates = effective_dates(" ".join([h["title"], *(x["text"] for x in hs)]))
        if not dates:
            return text
        if (d := dates[-1]) > config.TODAY:
            upcoming.append(d)
            return (f"{text} ; date d'effet annoncée : {long_date(d, False)}, dans {(d - config.TODAY).days} jours, "
                    "PAS ENCORE EN VIGUEUR")
        return f"{text} ; date d'effet : {long_date(d, False)}, en vigueur"
    lines = [f"Constat (calculé) : {len(groups)} contenu(s) traitent de « {topic} »."]
    if len(groups) == 1:
        lines.append(f"- Seul contenu : {label(groups[0])}. Pas de comparaison possible entre contenus.")
    else:
        lines.append("Du plus récent au plus ancien (en cas de désaccord, une information plus récente annonce "
                     "souvent un changement que les contenus plus anciens n'ont pas repris) :")
        lines += [f"{i}. {label(hs)}" for i, hs in enumerate(groups, 1)]
    if dropped:
        lines.append(f"- {dropped} contenu(s) hors sujet écarté(s) des résultats de la recherche.")
    if upcoming:
        # Constaté avec Qwen : il proposait de remplacer tout de suite le tarif actuel par celui de 2027
        lines.append(f"Changement annoncé, pas encore en vigueur : jusqu'au {long_date(min(upcoming), False)}, "
                     "l'information actuelle reste valable. Correction attendue : annoncer le changement et sa date "
                     "sur les contenus plus anciens, sans remplacer l'information actuelle.")
    return "\n".join(lines)


@tool(args_schema=S.AuditPageArgs)
def audit_page(page: str) -> str:
    """Audit éditorial d'une page (URL, alias ou titre) : fraîcheur, années citées dépassées,
    meta description, phrases longues (lisibilité / FALC). Renvoie aussi le texte complet de la page."""
    n = _find_node(page)
    if not n:
        return "Page introuvable."
    text = n.text
    findings = []
    age = (config.TODAY - n.changed).days // 30
    findings.append(f"Dernière mise à jour : {n.changed} (il y a {age} mois)")
    old_years = sorted({int(y) for y in re.findall(r"\b(20\d\d)\b", text) if int(y) < config.TODAY.year})
    if old_years:
        findings.append(f"Années citées potentiellement dépassées : {', '.join(map(str, old_years))}")
    if n.meta_description is not None:
        md = n.meta_description.strip()
        findings.append("Meta description : manquante" if not md else f"Meta description : {len(md)} caractères")
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    long_ones = [s for s in sentences if len(s.split()) > 25]
    findings.append(f"Nombre de mots : {len(text.split())}, phrases de plus de 25 mots : {len(long_ones)}")
    return (f"AUDIT de « {n.title} » ({n.url})\n- " + "\n- ".join(findings)
            + f"\n\nTEXTE DE LA PAGE :\n{text}")


CITIZEN_INFO_TOOLS = [search_site, get_opening_hours, get_agenda, query_content]
DEMARCHES_TOOLS = [search_site, create_request, get_request_status]
EDITORIAL_TOOLS = [list_stale_content, compare_sources, audit_page, query_content]
