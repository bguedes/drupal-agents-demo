"""Graphe multi-agents LangGraph.

    mode « citoyen »   : routeur -> agent Info citoyen  <-> outils
                                  -> agent Démarches     <-> outils (CRM)
                                  -> réponse hors périmètre
    mode « editorial » : agent Copilote éditorial <-> outils d'audit

Chaque agent est une boucle « LLM avec outils -> exécution des outils -> LLM » jusqu'à la réponse finale.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from pydantic import ValidationError

from . import config, tracing
from .fr_dates import cited_dates, iso_dates, long_date, without_dates
from .schemas import RouteDecision, slug
from .tool_errors import tool_argument_error
from .tool_types import CONTENT_TYPE_ALIASES
from .tools import (NEWER_NEWS, CITIZEN_INFO_TOOLS, DEMARCHES_TOOLS, EDITORIAL_TOOLS, repair_links, sanitize_links,
                    sanitize_phones, search_site)

log = logging.getLogger("valmont.graph")


class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    mode: Literal["citoyen", "editorial"]
    route: str
    route_secours: bool  # True si la route vient des règles de secours (sortie du routeur inexploitable)


TODAY_FR = config.TODAY.strftime("%d/%m/%Y")

ROUTER_PROMPT = """Tu es le routeur de l'assistant du site de la Ville de Valmont-sur-Seine.
Classe la DERNIÈRE demande de l'usager dans une seule catégorie :
- "info" : question d'information (horaires, tarifs, pièces à fournir, actualités, agenda et sorties,
  magazine municipal, comment faire une démarche)
- "demarche" : l'usager veut signaler un problème, faire une demande ou suivre une demande existante (numéro VLM-...),
  ou il répond à une question posée pour créer une demande (nom, e-mail, précisions)
- "hors_sujet" : sans rapport avec la ville ou ses services
Réponds uniquement avec l'objet JSON demandé : {"route": "info"}, {"route": "demarche"} ou {"route": "hors_sujet"}"""

INFO_PROMPT = f"""Tu es l'assistant virtuel du site de la Ville de Valmont-sur-Seine. Nous sommes le {TODAY_FR}.
Règles :
- Réponds UNIQUEMENT à partir des contenus du site, obtenus avec tes outils. Appelle toujours un outil avant de répondre.
- Choix de l'outil : search_site pour presque toutes les questions (tarifs, conditions, délais, démarches),
  sans filtre ; get_opening_hours pour un horaire ; get_agenda pour les événements à venir (sorties,
  cérémonies, conseil municipal) ; query_content seulement pour lister des contenus
  (ex. « les actualités du mois »).
- Si un outil ne renvoie rien, réessaie avec search_site et une formulation plus simple avant de conclure.
- Donne directement la réponse : le montant, l'horaire, le délai ou la démarche. Ne renvoie pas seulement vers une page.
  Si l'usager donne une valeur (quotient familial, âge, date...), applique-la : indique la tranche qui le concerne
  et le résultat.
- Chaque extrait indique sa date de mise à jour. Si deux contenus se contredisent (ex. une page et une actualité),
  applique le plus récent, et signale en une phrase que l'autre contenu n'est pas à jour.
- Si l'information n'est pas sur le site, dis-le et oriente vers l'accueil de la mairie (01 30 00 00 00).
- N'invente jamais un tarif, un horaire, un délai ni une adresse web. Ne cite que des URL présentes dans les
  résultats de tes outils.
- Vouvoie toujours l'usager. Réponse courte et claire, en français. Termine par « Sources : » suivi des URL utilisées."""

DEMARCHES_PROMPT = f"""Tu es l'agent Démarches de la Ville de Valmont-sur-Seine. Nous sommes le {TODAY_FR}.
Tu aides l'usager à signaler un problème ou faire une demande, puis tu l'enregistres dans le CRM.
Procédure :
1. Comprends la demande. Si utile, vérifie sur le site avec search_site comment elle est traitée.
2. Avant de créer la demande, il te faut : une description précise (avec le lieu si c'est un signalement),
   le nom et l'adresse e-mail de l'usager. Demande ce qui manque, en une seule question.
3. Appelle create_request, puis donne le numéro de suivi et le délai annoncé.
Pour suivre une demande existante, utilise get_request_status.
Ne crée jamais de demande sans nom ni e-mail. Vouvoiement, réponses courtes."""

EDITORIAL_PROMPT = f"""Tu es le copilote éditorial des contributeurs du site Drupal de la Ville de Valmont-sur-Seine.
Nous sommes le {TODAY_FR}.
Tu aides à garder le site juste et lisible :
- contenus obsolètes ou sans meta description : list_stale_content (ne renseigne months que si le contributeur
  donne une durée), puis rappelle le seuil d'ancienneté appliqué, indiqué par l'outil. Si le contributeur donne
  une nouvelle durée, même en relance (« et depuis plus de 2 ans ? »), rappelle list_stale_content avec months
  en mois (2 ans = 24) : ne filtre jamais toi-même un résultat précédent ;
- inventaire ciblé (contenus d'un service, d'une thématique, d'une période, champs comme la meta description) :
  query_content ;
- informations contradictoires entre pages (tarifs, horaires, délais) : compare_sources, un appel par sujet,
  puis indique précisément quelles pages se contredisent, laquelle est la plus récente et quelle correction faire.
  Si un changement n'est pas encore en vigueur, propose de l'annoncer, sans remplacer l'information actuelle ;
- audit ou réécriture d'une page : audit_page, puis propose un texte corrigé et une meta description de
  150 caractères maximum. Texte en langage clair, inspiré du FALC : vouvoiement, une idée par phrase, phrases
  de 15 mots au plus, étapes numérotées pour une démarche, liste à puces pour les pièces à fournir, pas de
  sigle sans explication.
Appuie-toi uniquement sur les résultats des outils. N'invente jamais une date, un montant, un horaire ou un
contact : une information à mettre à jour que les outils ne donnent pas devient un emplacement à remplir, par
exemple [à compléter par le service Éducation : dates d'inscription]. N'écris pas qu'une démarche est ouverte
si les outils ne le disent pas. Présente tes constats en listes, avec les URL concernées.
Tes propositions sont soumises à validation humaine avant publication."""

OFF_TOPIC = ("Je suis l'assistant du site de la Ville de Valmont-sur-Seine : je peux vous renseigner sur les "
             "services municipaux et vos démarches, ou enregistrer un signalement. Que puis-je faire pour vous ?")


def llm():
    from .llm import chat_model
    return chat_model()


def _recent(messages: list[AnyMessage], n: int = 14) -> list[AnyMessage]:
    """Garde les n derniers messages sans commencer par un résultat d'outil orphelin."""
    msgs = messages[-n:]
    while msgs and isinstance(msgs[0], ToolMessage):
        msgs = msgs[1:]
    return msgs


def _heuristic_route(text: str) -> str:
    t = text.lower()
    if re.search(r"\bvlm-\d{4}-\d+", t) or re.search(
            r"signal|nid|lampadaire|éclairage|eclairage|dépôt sauvage|depot sauvage|tag\b|réclamation|"
            r"je veux faire une demande|déclarer|prendre rendez|rdv encombrant|@", t):
        return "demarche"
    return "info"


def _router_model():
    """LLM contraint par le schéma de RouteDecision : le serveur de modèles ne peut produire qu'une route valide."""
    schema = RouteDecision.model_json_schema()
    return llm().bind(response_format={"type": "json_schema",
                                       "json_schema": {"name": "route", "strict": True, "schema": schema}})


def parse_route(raw: str) -> RouteDecision | None:
    """Valide la sortie du routeur avec Pydantic ; tolère un texte autour de l'objet JSON."""
    match = re.search(r"\{.*?\}", raw or "", flags=re.S)
    if not match:
        return None
    try:
        return RouteDecision.model_validate_json(match.group(0))
    except ValidationError:
        return None


def router(state: State) -> dict:
    convo = "\n".join(f"{'Usager' if isinstance(m, HumanMessage) else 'Assistant'} : {m.content}"
                      for m in _recent(state["messages"], 6)
                      if isinstance(m, (HumanMessage, AIMessage)) and m.content)
    decision = None
    try:
        decision = parse_route(_router_model().invoke([SystemMessage(ROUTER_PROMPT), HumanMessage(convo)]).content)
    except Exception:  # serveur de modèles indisponible : les règles de secours prennent le relais
        log.warning("Routeur indisponible, routage de secours", exc_info=True)
    if decision is None:
        # Harness : sortie absente ou invalide, la route est choisie par des règles (visible dans la trace)
        return {"route": _heuristic_route(state["messages"][-1].content), "route_secours": True}
    return {"route": decision.route, "route_secours": False}


def _turn_messages(messages: list[AnyMessage]) -> list[AnyMessage]:
    """Messages du tour en cours (depuis la dernière question de l'usager)."""
    for i in range(len(messages) - 1, -1, -1):
        if isinstance(messages[i], HumanMessage):
            return messages[i:]
    return messages


def _needs_fallback_search(messages: list[AnyMessage]) -> bool:
    """Le modèle s'apprête à répondre sans avoir lu le contenu du site : aucun search_site dans ce tour,
    et ses autres outils n'ont rien trouvé."""
    turn = _turn_messages(messages)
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


def _invented_emails(response: AIMessage, messages: list[AnyMessage]) -> list[str]:
    """Adresses passées à create_request qui n'apparaissent dans aucun message de l'usager (toute la conversation).
    Pydantic vérifie le format d'une adresse ; ce contrôle vérifie sa provenance."""
    said = " ".join(m.content.lower() for m in messages if isinstance(m, HumanMessage) and isinstance(m.content, str))
    emails = [str(call["args"].get("citizen_email", "")).strip() for call in response.tool_calls
              if call["name"] == "create_request"]
    return [email for email in emails if email.lower() not in said]


def _refuse_invented_email(response: AIMessage, invented: list[str]) -> list[AnyMessage]:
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


def _unrequested_filters(args: dict, question: str) -> list[str]:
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


def _unrequested_stale_months(args: dict, question: str) -> list[str]:
    """Seuil d'ancienneté de list_stale_content que la question ne justifie pas : sans durée demandée, la politique
    éditoriale du site (config.STALE_MONTHS) s'applique, pas une valeur choisie par le modèle (6 mois avec Qwen)."""
    return ["months"] if args.get("months") is not None and not DURATION_WORDS.search(_plain(question)) else []


# Arguments à contrôler par outil : renvoient les arguments que la question de l'usager ne justifie pas
UNREQUESTED_ARGS = {"search_site": _unrequested_filters, "list_stale_content": _unrequested_stale_months}


def _drop_unrequested_filters(response: AIMessage, question: str) -> AIMessage:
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


def _text_tool_call(text: str, tool_names: set[str]) -> dict | None:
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


def _repair_text_tool_call(response: AIMessage, tool_names: set[str]) -> AIMessage:
    """Harness : convertit en vrai appel d'outil un appel que le modèle a écrit dans le texte de sa réponse.
    Constaté avec Qwen2.5 14B en 4 bits : le marqueur <tool_call> sort sous forme de caractères parasites
    (« علينе »), le serveur ne reconnaît pas l'appel et le JSON brut s'affichait comme réponse finale."""
    if response.tool_calls or not isinstance(response.content, str):
        return response
    call = _text_tool_call(response.content, tool_names)
    if not call:
        return response
    return AIMessage("", tool_calls=[call], id=response.id,
                     response_metadata={**(response.response_metadata or {}), "appel_outil_repare": call["name"]})


PLACEHOLDER = re.compile(r"\[[^\]]*\]")


def _unsourced_dates(answer: str, turn: list[AnyMessage]) -> list[str]:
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


def _flag_unsourced_dates(response: AIMessage, turn: list[AnyMessage]) -> AIMessage:
    """Harness : signale dans la réponse les dates sans source, sans modifier le texte proposé (un remplacement
    automatique pourrait le rendre incohérent). Le contributeur valide avant publication."""
    if response.tool_calls or not isinstance(response.content, str):
        return response
    unsourced = _unsourced_dates(response.content, turn)
    if unsourced:
        response.content += ("\n\n⚠️ À vérifier avant publication : ces dates ne figurent dans aucun contenu du "
                             f"site consulté : {', '.join(unsourced)}. Faites-les confirmer par le service concerné.")
        response.response_metadata["donnees_non_sourcees"] = unsourced
    return response


PLAIN_MONTHS = ("janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre",
                "novembre", "decembre")
SINCE_MONTH = re.compile(r"\b(?:depuis|apres|a partir|a compter|publiees? en|parues? en|en)(?: d[eu']?| le)?"
                         r" (?:(1er|\d{1,2}) )?(" + "|".join(PLAIN_MONTHS) + r")\b")


def _since_month(question: str) -> str | None:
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


def _correct_month_dates(response: AIMessage, question: str) -> AIMessage:
    """Harness : la date d'un filtre « depuis octobre » est recalculée par le code (le plus récent mois d'octobre
    passé). Constaté avec Gemma 4 : updated_after="2024-10-01" pour « les actualités publiées depuis octobre »,
    en décembre 2026 ; la réponse n'était juste que parce que le modèle avait relu les dates lui-même."""
    expected = _since_month(question)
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


def _strip_tool_blocks(response: AIMessage) -> AIMessage:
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


def _agent(prompt: str, tools: list, fallback_search: bool = False, email_check: bool = False,
           source_check: bool = False):
    tool_names = {t.name for t in tools}

    def node(state: State) -> dict:
        model = llm().bind_tools(tools)

        def ask(messages):  # chaque réponse du modèle passe par la réparation des appels d'outil écrits en texte
            return _repair_text_tool_call(model.invoke(messages), tool_names)

        history = [SystemMessage(prompt)] + _recent(state["messages"])
        response = ask(history)
        # Harness : un filtre de recherche que l'usager n'a pas demandé est retiré avant l'exécution
        response = _drop_unrequested_filters(response, _turn_messages(state["messages"])[0].content)
        response = _correct_month_dates(response, _turn_messages(state["messages"])[0].content)
        extra = []
        if email_check and (invented := _invented_emails(response, state["messages"])):
            # Harness : le modèle allait créer une demande avec une adresse que l'usager n'a pas donnée.
            # L'appel est refusé, le modèle doit redemander l'adresse ; s'il en invente encore une, le harness
            # pose lui-même la question à l'usager.
            extra = _refuse_invented_email(response, invented)
            response = ask(history + extra)
            if _invented_emails(response, state["messages"]) or response.tool_calls:
                response = AIMessage(EMAIL_QUESTION)
        if fallback_search and not response.tool_calls and _needs_fallback_search(state["messages"]):
            # Harness : le modèle allait conclure sans avoir cherché dans le texte du site.
            # On lance nous-mêmes la recherche avec la question de l'usager, puis on lui redonne la main.
            question = _turn_messages(state["messages"])[0].content
            call_id = f"repli_{uuid.uuid4().hex[:8]}"
            extra = [AIMessage("", tool_calls=[{"name": "search_site", "args": {"query": question}, "id": call_id}],
                               response_metadata={"repli_harness": True}),
                     search_site.invoke({"type": "tool_call", "id": call_id, "name": "search_site",
                                         "args": {"query": question}})]
            response = ask(history + extra)
        response = _strip_tool_blocks(response)
        if not response.tool_calls and isinstance(response.content, str):
            # Garde-fou déterministe : un lien abîmé dont le chemin désigne une seule page du site est réparé,
            # puis un lien qui ne pointe pas vers un contenu réel du site est retiré
            response.content, repaired = repair_links(response.content)
            if repaired:
                response.response_metadata["liens_repares"] = repaired
            response.content, removed = sanitize_links(response.content)
            if removed:
                response.response_metadata["liens_retires"] = removed
            # De même pour un numéro de téléphone absent du site (complété s'il est tronqué sans ambiguïté)
            response.content, phones = sanitize_phones(response.content)
            if phones:
                response.response_metadata["telephones_corriges"] = phones
        if source_check:
            response = _flag_unsourced_dates(response, _turn_messages(state["messages"]) + extra)
        return {"messages": extra + [response]}
    return node


def off_topic(state: State) -> dict:
    return {"messages": [AIMessage(OFF_TOPIC)]}


def _needs_tools(state: State) -> str:
    last = state["messages"][-1]
    return "tools" if isinstance(last, AIMessage) and last.tool_calls else "end"


def build_graph():
    g = StateGraph(State)
    g.add_node("routeur", router)
    g.add_node("agent_info", _agent(INFO_PROMPT, CITIZEN_INFO_TOOLS, fallback_search=True))
    g.add_node("outils_info", ToolNode(CITIZEN_INFO_TOOLS, handle_tool_errors=tool_argument_error))
    g.add_node("agent_demarches", _agent(DEMARCHES_PROMPT, DEMARCHES_TOOLS, email_check=True))
    g.add_node("outils_demarches", ToolNode(DEMARCHES_TOOLS, handle_tool_errors=tool_argument_error))
    g.add_node("agent_editorial", _agent(EDITORIAL_PROMPT, EDITORIAL_TOOLS, source_check=True))
    g.add_node("outils_editorial", ToolNode(EDITORIAL_TOOLS, handle_tool_errors=tool_argument_error))
    g.add_node("hors_sujet", off_topic)

    g.add_conditional_edges(START, lambda s: "agent_editorial" if s.get("mode") == "editorial" else "routeur",
                            ["agent_editorial", "routeur"])
    g.add_conditional_edges("routeur", lambda s: {"info": "agent_info", "demarche": "agent_demarches"}
                            .get(s["route"], "hors_sujet"), ["agent_info", "agent_demarches", "hors_sujet"])
    for name in ("info", "demarches", "editorial"):
        g.add_conditional_edges(f"agent_{name}", _needs_tools, {"tools": f"outils_{name}", "end": END})
        g.add_edge(f"outils_{name}", f"agent_{name}")
    g.add_edge("hors_sujet", END)
    return g.compile(checkpointer=MemorySaver())


# Garde-fous du harness, tels qu'ils apparaissent dans la trace (SSE, ligne de commande, Langfuse)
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


@dataclass(frozen=True)
class GuardrailNotice:
    """Garde-fou déclenché hors d'un message d'agent (routeur), transmis à on_event comme une étape."""
    name: str
    details: str


ROUTE_FALLBACK_NOTICE = GuardrailNotice(GUARDRAIL_ROUTE, "sortie du routeur inexploitable : route choisie par règles")


def guardrails_of(message) -> list[str]:
    """Garde-fous déclenchés par un message : ceux de l'agent (marqués dans response_metadata par _agent), ou
    l'ajout d'actualités plus récentes par search_site (dans l'artefact du résultat)."""
    if isinstance(message, ToolMessage):
        return [GUARDRAIL_NEWER] if (message.artifact or {}).get(NEWER_NEWS) else []
    if not isinstance(message, AIMessage):
        return []
    meta = message.response_metadata or {}
    return ([GUARDRAIL_FALLBACK] if meta.get("repli_harness") else []) + \
        ([GUARDRAIL_LINKS] if meta.get("liens_retires") else []) + \
        ([GUARDRAIL_EMAIL] if meta.get("email_non_fourni") else []) + \
        ([GUARDRAIL_FILTER] if meta.get("filtres_retires") else []) + \
        ([GUARDRAIL_REPAIRED] if meta.get("appel_outil_repare") else []) + \
        ([GUARDRAIL_UNSOURCED] if meta.get("donnees_non_sourcees") else []) + \
        ([GUARDRAIL_PHONE] if meta.get("telephones_corriges") else []) + \
        ([GUARDRAIL_DATE] if meta.get("dates_corrigees") else []) + \
        ([GUARDRAIL_BLOCK] if meta.get("blocs_outil_retires") else []) + \
        ([GUARDRAIL_LINK_REPAIRED] if meta.get("liens_repares") else [])


@dataclass(frozen=True)
class TurnResult:
    answer: str
    trace_id: str | None = None  # trace Langfuse du tour (None si la traçabilité est désactivée)


def run_turn_traced(graph, question: str, mode: str, thread_id: str, on_event=None) -> TurnResult:
    """Exécute un tour de conversation, tracé dans Langfuse si activé ;
    on_event(node, message) reçoit chaque étape pour la trace affichée à l'écran."""
    with tracing.trace_turn(question, mode, thread_id) as trace:
        cfg = {"configurable": {"thread_id": f"{mode}-{thread_id}"}, "recursion_limit": 20}
        if trace.callbacks:
            cfg["callbacks"] = trace.callbacks
        answer = ""
        for update in graph.stream({"messages": [HumanMessage(question)], "mode": mode}, cfg, stream_mode="updates"):
            for node, payload in update.items():
                if not payload:
                    continue
                if "route" in payload:
                    trace.route = payload["route"]
                    if on_event:
                        on_event(node, payload["route"])
                    if payload.get("route_secours"):
                        trace.guardrails.append(GUARDRAIL_ROUTE)
                        if on_event:
                            on_event(node, ROUTE_FALLBACK_NOTICE)
                for m in payload.get("messages", []):
                    trace.guardrails.extend(g for g in guardrails_of(m) if g not in trace.guardrails)
                    if on_event:
                        on_event(node, m)
                    if isinstance(m, AIMessage) and not m.tool_calls and m.content:
                        answer = m.content
        trace.answer = answer
    return TurnResult(answer=answer, trace_id=trace.trace_id)


def run_turn(graph, question: str, mode: str, thread_id: str, on_event=None) -> str:
    """Comme run_turn_traced, sans le détail de la trace : renvoie la réponse."""
    return run_turn_traced(graph, question, mode, thread_id, on_event).answer
