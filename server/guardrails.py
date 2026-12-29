"""Garde-fous déterministes : les règles métier, sans LangGraph ni middleware.

Ce module dit quoi vérifier et comment corriger ; server/harness.py dit quand (les middlewares des agents) et
server/tracing.py l'enregistre dans Langfuse. Une règle reçoit un message du modèle et renvoie le message corrigé, dont
response_metadata garde le détail de la correction : guardrails_of et details_of le relisent pour les événements SSE,
la ligne de commande et Langfuse.

Il ne dépend ni du graphe, ni des outils, ni de la traçabilité : chaque règle se teste seule.
Les liens et les téléphones sont vérifiés sur les contenus du site, dans server/tools.py.
"""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from datetime import date

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, ToolMessage

from . import config
from .config import TODAY_FR
from .fr_dates import cited_dates, iso_dates, long_date, without_dates
from .schemas import slug
from .tool_types import CONTENT_TYPE_ALIASES

# ---------------------------------------------------------------- noms et détails affichés

# Noms des garde-fous dans la trace (SSE, ligne de commande, Langfuse)
GUARDRAIL_FALLBACK = "recherche_de_repli"
GUARDRAIL_LINKS = "liens_retires"
GUARDRAIL_ROUTE = "routage_de_secours"
GUARDRAIL_EMAIL = "email_non_fourni"
GUARDRAIL_FILTER = "filtre_non_demande"
GUARDRAIL_NEWER = "actualite_plus_recente"
GUARDRAIL_REPAIRED = "appel_outil_repare"
GUARDRAIL_UNSOURCED = "donnee_non_sourcee"
GUARDRAIL_PHONE = "telephone_corrige"
GUARDRAIL_DATE = "date_corrigee"
GUARDRAIL_BLOCK = "bloc_outil_retire"
GUARDRAIL_LINK_REPAIRED = "lien_repare"

# Garde-fous qui complètent une recherche sans corriger le modèle : pas de niveau WARNING dans Langfuse
INFO_GUARDRAILS = frozenset({GUARDRAIL_NEWER})

NEWER_NEWS = "actualites_plus_recentes"  # clé de l'artefact de search_site et de get_opening_hours

# Clé de response_metadata posée par chaque garde-fou d'un agent, dans l'ordre d'affichage
METADATA_KEYS = {
    GUARDRAIL_FALLBACK: "repli_harness",
    GUARDRAIL_LINKS: "liens_retires",
    GUARDRAIL_EMAIL: "email_non_fourni",
    GUARDRAIL_FILTER: "filtres_retires",
    GUARDRAIL_REPAIRED: "appel_outil_repare",
    GUARDRAIL_UNSOURCED: "donnees_non_sourcees",
    GUARDRAIL_PHONE: "telephones_corriges",
    GUARDRAIL_DATE: "dates_corrigees",
    GUARDRAIL_BLOCK: "blocs_outil_retires",
    GUARDRAIL_LINK_REPAIRED: "liens_repares",
}
# Explication des garde-fous dont la métadonnée n'est pas une liste de corrections à afficher
GUARDRAIL_DETAILS = {
    GUARDRAIL_FALLBACK: "réponse sans lecture du site : recherche lancée par le harness",
    GUARDRAIL_EMAIL: "adresse e-mail absente des messages de l'usager : demande non créée, adresse redemandée",
    GUARDRAIL_REPAIRED: "appel d'outil écrit en texte par le modèle : converti en appel et exécuté",
}


@dataclass(frozen=True)
class GuardrailNotice:
    """Garde-fou déclenché hors d'un message d'agent (routeur), transmis à on_event comme une étape."""
    name: str
    details: str


ROUTE_FALLBACK_NOTICE = GuardrailNotice(GUARDRAIL_ROUTE, "sortie du routeur inexploitable : route choisie par règles")


def guardrails_of(message) -> list[str]:
    """Garde-fous déclenchés par un message : ceux de l'agent (marqués dans response_metadata), ou l'ajout
    d'actualités plus récentes par search_site ou get_opening_hours (dans l'artefact du résultat)."""
    if isinstance(message, ToolMessage):
        return [GUARDRAIL_NEWER] if (message.artifact or {}).get(NEWER_NEWS) else []
    if not isinstance(message, AIMessage):
        return []
    meta = message.response_metadata or {}
    return [name for name, key in METADATA_KEYS.items() if meta.get(key)]


def details_of(message, name: str) -> str | list[str]:
    """Détail d'un garde-fou déclenché par ce message : une explication, ou la liste des corrections."""
    if name in GUARDRAIL_DETAILS:
        return GUARDRAIL_DETAILS[name]
    if isinstance(message, ToolMessage):
        return (message.artifact or {}).get(NEWER_NEWS, [])
    return (message.response_metadata or {}).get(METADATA_KEYS.get(name, ""), [])


# ---------------------------------------------------------------- lecture de la conversation

def recent_messages(messages: list[AnyMessage], n: int = 14) -> list[AnyMessage]:
    """Garde les n derniers messages sans commencer par un résultat d'outil orphelin."""
    msgs = messages[-n:]
    while msgs and isinstance(msgs[0], ToolMessage):
        msgs = msgs[1:]
    return msgs


def turn_messages(messages: list[AnyMessage]) -> list[AnyMessage]:
    """Messages du tour en cours (depuis la dernière question de l'usager)."""
    for i in range(len(messages) - 1, -1, -1):
        if isinstance(messages[i], HumanMessage):
            return messages[i:]
    return messages


# ---------------------------------------------------------------- règles

def needs_fallback_search(messages: list[AnyMessage]) -> bool:
    """Le modèle s'apprête à répondre sans avoir lu le contenu du site : aucun search_site dans ce tour,
    et ses autres outils n'ont rien trouvé."""
    turn = turn_messages(messages)
    # Un appel refusé par le schéma (status « error ») n'a rien lu : il compte comme une recherche sans résultat
    tool_msgs = [m for m in turn if isinstance(m, ToolMessage)]
    if any(m.name == "search_site" and m.status != "error" for m in tool_msgs):
        return False
    return not tool_msgs or all(m.status == "error" or m.content.startswith(("Aucun contenu", "Service non trouvé"))
                                for m in tool_msgs)


EMAIL_REFUSAL = ("Refusé par le harness : l'adresse e-mail {email} n'a pas été donnée par l'usager. "
                 "N'invente jamais une adresse : demande à l'usager son adresse e-mail complète, "
                 "sans créer la demande.")
EMAIL_QUESTION = ("Pour enregistrer votre demande, j'ai besoin de votre adresse e-mail complète "
                  "(par exemple prenom.nom@exemple.fr). Pouvez-vous me l'indiquer ?")
NOT_RUN = "Appel non exécuté : l'adresse e-mail de la demande doit d'abord être demandée à l'usager."


def invented_emails(response: AIMessage, messages: list[AnyMessage]) -> list[str]:
    """Adresses passées à create_request qui n'apparaissent dans aucun message de l'usager (toute la conversation).
    Pydantic vérifie le format d'une adresse ; ce contrôle vérifie sa provenance."""
    said = " ".join(m.content.lower() for m in messages if isinstance(m, HumanMessage) and isinstance(m.content, str))
    emails = [str(call["args"].get("citizen_email", "")).strip() for call in response.tool_calls
              if call["name"] == "create_request"]
    return [email for email in emails if email.lower() not in said]


def refuse_invented_email(response: AIMessage, invented: list[str]) -> list[AnyMessage]:
    """L'appel du modèle, marqué pour la trace, et les réponses du harness à chacun de ses appels d'outils."""
    blocked = AIMessage(response.content, tool_calls=response.tool_calls,
                        response_metadata={**(response.response_metadata or {}), "email_non_fourni": invented})
    answers = [ToolMessage(EMAIL_REFUSAL.format(email=call["args"].get("citizen_email", ""))
                           if call["name"] == "create_request" else NOT_RUN,
                           tool_call_id=call["id"], name=call["name"], status="error")
               for call in response.tool_calls]
    return [blocked, *answers]


# Mots de la question qui justifient chaque filtre de search_site (comparés sans accents ni majuscules)
TYPE_WORDS = {
    "page": ("demarche", "formulaire", "procedure", "page"),
    "article": ("actualite", "actu", "news", "annonce", "communique", "nouvelle"),
    "faq": ("faq", "question frequente", "questions frequentes"),
    "evenement": ("agenda", "evenement", "sortie", "manifestation", "concert", "spectacle", "exposition"),
    "publication": ("magazine", "mag", "publication", "bulletin", "numero"),
}
DATE_WORDS = re.compile(r"\b(20\d\d|depuis|recent|recemment|dernier|derniere|derniers|dernieres|ce mois|cette annee|"
                        r"janvier|fevrier|mars|avril|mai|juin|juillet|aout|septembre|octobre|novembre|decembre)\b")


def _plain(text: str) -> str:
    """Minuscules sans accents, mots séparés par des espaces (pour chercher un mot dans la question)."""
    return " " + re.sub(r"[^a-z0-9]+", " ", slug(text)).strip() + " "


def unrequested_filters(args: dict, question: str) -> list[str]:
    """Filtres de search_site que la question de l'usager ne justifie pas. Un filtre non demandé masque des
    contenus : avec content_type "page", l'actualité qui annonce les nouveaux tarifs n'est jamais lue."""
    said, dropped = _plain(question), []
    kind = CONTENT_TYPE_ALIASES.get(slug(str(args.get("content_type") or "all")), args.get("content_type"))
    if kind not in (None, "", "all") and not any(f" {w}" in said for w in TYPE_WORDS.get(kind, ())):
        dropped.append("content_type")
    service = str(args.get("service") or "").strip()
    if service and not any(f" {w}" in said for w in _plain(service).split() if len(w) >= 4):
        dropped.append("service")
    if str(args.get("updated_after") or "").strip() and not DATE_WORDS.search(said):
        dropped.append("updated_after")
    return dropped


# Une durée ou une date dans la question justifie le seuil d'ancienneté de list_stale_content
DURATION_WORDS = re.compile(
    r"\b(\d+|un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|douze|dix huit|vingt quatre)\s+"
    r"(jours?|semaines?|mois|trimestres?|semestres?|ans?|annees?)\b"
    r"|\b(depuis|avant|plus de|moins de)\b.*\b(20\d\d|an|ans|annee|annees|mois)\b"
    r"|\b(semestre|trimestre)\b")


def unrequested_stale_months(args: dict, question: str) -> list[str]:
    """Seuil d'ancienneté de list_stale_content que la question ne justifie pas : sans durée demandée, la politique
    éditoriale du site (config.STALE_MONTHS) s'applique, pas une valeur choisie par le modèle (6 mois avec Qwen)."""
    return ["months"] if args.get("months") is not None and not DURATION_WORDS.search(_plain(question)) else []


# Arguments à contrôler par outil : renvoient les arguments que la question de l'usager ne justifie pas
UNREQUESTED_ARGS = {"search_site": unrequested_filters, "list_stale_content": unrequested_stale_months}


def drop_unrequested_filters(response: AIMessage, question: str) -> AIMessage:
    """Retire de chaque appel à search_site ou list_stale_content les filtres que l'usager n'a pas demandés
    (nouveau message, marqué pour la trace) ; renvoie le message tel quel si rien n'est retiré."""
    calls, removed = [], []
    for call in response.tool_calls:
        check = UNREQUESTED_ARGS.get(call["name"])
        dropped = check(call["args"], question) if check else []
        if dropped:
            removed.extend(f"{k}={call['args'][k]}" for k in dropped)
            call = {**call, "args": {k: v for k, v in call["args"].items() if k not in dropped}}
        calls.append(call)
    if not removed:
        return response
    return AIMessage(response.content, tool_calls=calls, id=response.id,
                     response_metadata={**(response.response_metadata or {}), "filtres_retires": removed})


def text_tool_call(text: str, tool_names: set[str]) -> dict | None:
    """Appel d'outil écrit en texte dans la réponse au lieu d'être émis comme appel structuré :
    {"name": "compare_sources", "arguments": {...}}, avec ou sans balises <tool_call> autour. None sinon."""
    decoder = json.JSONDecoder()
    for start in (m.start() for m in re.finditer(r"\{", text)):
        try:
            value, _ = decoder.raw_decode(text, start)
        except ValueError:
            continue
        if not isinstance(value, dict) or value.get("name") not in tool_names:
            continue
        args = value.get("arguments", value.get("args", {}))
        if isinstance(args, str):  # certains serveurs encodent les arguments en chaîne JSON
            try:
                args = json.loads(args)
            except ValueError:
                continue
        if isinstance(args, dict):
            return {"name": value["name"], "args": args, "id": f"repare_{uuid.uuid4().hex[:8]}"}
    return None


def repair_text_tool_call(response: AIMessage, tool_names: set[str]) -> AIMessage:
    """Harness : convertit en vrai appel d'outil un appel que le modèle a écrit dans le texte de sa réponse.
    Constaté avec Qwen2.5 14B en 4 bits : le marqueur <tool_call> sort sous forme de caractères parasites
    (« علينе »), le serveur ne reconnaît pas l'appel et le JSON brut s'affichait comme réponse finale."""
    if response.tool_calls or not isinstance(response.content, str):
        return response
    call = text_tool_call(response.content, tool_names)
    if not call:
        return response
    return AIMessage("", tool_calls=[call], id=response.id,
                     response_metadata={**(response.response_metadata or {}), "appel_outil_repare": call["name"]})


PLACEHOLDER = re.compile(r"\[[^\]]*\]")


def unsourced_dates(answer: str, turn: list[AnyMessage]) -> list[str]:
    """Dates et années de la réponse qu'aucune source du tour ne contient (question, résultats d'outils, date du
    jour). Les emplacements à remplir ([à compléter : ...]) ne comptent pas. Constaté avec Qwen sur l'audit de la
    page Inscriptions scolaires : il a décalé les années (« du 1er février au 31 mars 2026 ») au lieu de laisser
    la date à compléter, et la période proposée était déjà passée."""
    sources = " ".join(m.content for m in turn if isinstance(m, (HumanMessage, ToolMessage))
                       and isinstance(m.content, str)) + f" {TODAY_FR}"
    text = PLACEHOLDER.sub(" ", answer)
    known_dates = cited_dates(sources) | iso_dates(sources)
    known_years = set(re.findall(r"\b20\d\d\b", sources))
    dates = sorted(d for d in cited_dates(text) if d not in known_dates)
    covered = {str(d.year) for d in dates}
    years = sorted(y for y in set(re.findall(r"\b20\d\d\b", without_dates(text)))
                   if y not in known_years and y not in covered)
    return [long_date(d, False) for d in dates] + years


def flag_unsourced_dates(response: AIMessage, turn: list[AnyMessage]) -> AIMessage:
    """Harness : signale dans la réponse les dates sans source, sans modifier le texte proposé (un remplacement
    automatique pourrait le rendre incohérent). Le contributeur valide avant publication."""
    if response.tool_calls or not isinstance(response.content, str):
        return response
    unsourced = unsourced_dates(response.content, turn)
    if unsourced:
        response.content += ("\n\n⚠️ À vérifier avant publication : ces dates ne figurent dans aucun contenu du "
                             f"site consulté : {', '.join(unsourced)}. Faites-les confirmer par le service concerné.")
        response.response_metadata["donnees_non_sourcees"] = unsourced
    return response


PLAIN_MONTHS = ("janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre",
                "novembre", "decembre")
SINCE_MONTH = re.compile(r"\b(?:depuis|apres|a partir|a compter|publiees? en|parues? en|en)(?: d[eu']?| le)?"
                         r" (?:(1er|\d{1,2}) )?(" + "|".join(PLAIN_MONTHS) + r")\b")


def since_month(question: str) -> str | None:
    """« depuis octobre » (sans année dans la question) -> date du plus récent 1er octobre passé, AAAA-MM-JJ.
    None si la question donne une année ou ne cite pas de mois."""
    said = _plain(question)
    if re.search(r"\b20\d\d\b", said) or not (m := SINCE_MONTH.search(said)):
        return None
    month, day = PLAIN_MONTHS.index(m.group(2)) + 1, 1 if m.group(1) in (None, "1er") else int(m.group(1))
    today = config.TODAY
    year = today.year if (month, day) <= (today.month, today.day) else today.year - 1
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


DATE_FILTER_TOOLS = {"search_site", "query_content"}


def correct_month_dates(response: AIMessage, question: str) -> AIMessage:
    """Harness : la date d'un filtre « depuis octobre » est recalculée par le code (le plus récent mois d'octobre
    passé). Constaté avec Gemma 4 : updated_after="2024-10-01" pour « les actualités publiées depuis octobre »,
    en décembre 2026 ; la réponse n'était juste que parce que le modèle avait relu les dates lui-même."""
    expected = since_month(question)
    if not expected:
        return response
    calls, fixed = [], []
    for call in response.tool_calls:
        given = str(call["args"].get("updated_after") or "")
        if call["name"] in DATE_FILTER_TOOLS and given and given != expected:
            fixed.append(f"updated_after={given} -> {expected}")
            call = {**call, "args": {**call["args"], "updated_after": expected}}
        calls.append(call)
    if not fixed:
        return response
    return AIMessage(response.content, tool_calls=calls, id=response.id,
                     response_metadata={**(response.response_metadata or {}), "dates_corrigees": fixed})


# C. blocs d'outil recopiés ou inventés dans la réponse finale
TOOL_BLOCK = re.compile(r"<(tool_response|tool_call|tool_result)>.*?(?:</\1>|$)|</?(?:tool_response|tool_call|tool_result)>",
                        re.S)


def strip_tool_blocks(response: AIMessage) -> AIMessage:
    """Harness : retire de la réponse finale les blocs <tool_response> ou <tool_call> écrits par le modèle.
    Constaté avec Qwen2.5 14B : après sa réponse, il a ajouté un faux <tool_response> avec une page et des tarifs
    de carte résident qui n'existent pas, présentés comme un résultat d'outil."""
    if response.tool_calls or not isinstance(response.content, str):
        return response
    blocks = [m.group(0) for m in TOOL_BLOCK.finditer(response.content)]
    if not blocks:
        return response
    text = TOOL_BLOCK.sub("", response.content)
    response.content = re.sub(r"(\n\s*-{3,}\s*)+$", "", text.strip()).strip()
    response.response_metadata["blocs_outil_retires"] = [" ".join(b.split())[:120] for b in blocks]
    return response
