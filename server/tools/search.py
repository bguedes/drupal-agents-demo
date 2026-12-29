"""Outils de recherche : dans le texte des contenus (search_site), ou dans leurs métadonnées (query_content)."""
from __future__ import annotations

from langchain_core.tools import tool

from ..core import tracing
from ..core.fr_dates import date_span
from ..core.guardrail_names import GUARDRAIL_NEWER, NEWER_NEWS
from ..knowledge import index
from ..knowledge.drupal_client import Node
from ..knowledge.nodes import all_nodes, plain
from . import schemas as S
from .related_news import format_news, newer_news


def _fmt_hit(h: dict) -> str:
    return (f"[{index.TYPE_LABELS.get(h['bundle'], h['bundle'])} | mise à jour le {h['changed']} | {h['url']}]\n"
            f"{h['text']}")


def _bundle(content_type: str) -> str | None:
    """Type Drupal à filtrer ; « all » = pas de filtre. Les variantes sont déjà ramenées aux valeurs du schéma."""
    return None if content_type == "all" else content_type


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
            blocks.extend(format_news(n) for page_url, n in news if page_url == h["url"])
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
    for n in all_nodes():
        if bundle and n.bundle != bundle:
            continue
        if service and plain(service) not in plain(n.service):
            continue
        if tag and not any(plain(tag) in plain(t) for t in n.tags):
            continue
        if title_contains and plain(title_contains) not in plain(n.title):
            continue
        if updated_before and n.changed.isoformat() >= updated_before:
            continue
        if updated_after and n.changed.isoformat() < updated_after:
            continue
        rows.append(n)
    if not rows:
        services = ", ".join(sorted({n.service for n in all_nodes() if n.service}))
        return ("Aucun contenu ne correspond à ces filtres (ils sont peut-être trop restrictifs : seules les pages "
                f"démarches ont un service). Services existants : {services}. "
                "Pour une question sur le contenu (tarif, condition, délai), utilisez search_site.")
    rows.sort(key=lambda n: n.changed, reverse=True)
    lines = [" | ".join(f"{f} : {_field(n, f)}" for f in wanted) for n in rows[:30]]
    more = f"\n({len(rows) - 30} autres résultats non affichés)" if len(rows) > 30 else ""
    return f"{len(rows)} contenu(s) :\n- " + "\n- ".join(lines) + more
