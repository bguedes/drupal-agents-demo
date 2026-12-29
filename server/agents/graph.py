"""Graphe multi-agents LangGraph.

    mode « citoyen »   : routeur -> agent Info citoyen  <-> outils
                                  -> agent Démarches     <-> outils (CRM)
                                  -> réponse hors périmètre
    mode « editorial » : agent Copilote éditorial <-> outils d'audit

Chaque agent est une boucle « LLM avec outils -> exécution des outils -> LLM » jusqu'à la réponse finale,
construite par create_agent (LangChain v1) ; ses garde-fous sont des middlewares (server/agents/harness.py),
dont les règles sont dans server/agents/guardrails.py.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from pydantic import ValidationError

from ..core import tracing
from ..core.config import TODAY_FR
from ..core.schemas import RouteDecision
from .guardrails import GUARDRAIL_ROUTE, ROUTE_FALLBACK_NOTICE, guardrails_of, recent_messages
from .harness import demarches_agent, editorial_agent, info_agent

log = logging.getLogger("valmont.graph")


class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    mode: Literal["citoyen", "editorial"]
    route: str
    route_secours: bool  # True si la route vient des règles de secours (sortie du routeur inexploitable)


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
    from ..core.llm import chat_model
    return chat_model()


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
                      for m in recent_messages(state["messages"], 6)
                      if isinstance(m, (HumanMessage, AIMessage)) and m.content)
    decision, raw = None, "routeur indisponible"
    try:
        raw = _router_model().invoke([SystemMessage(ROUTER_PROMPT), HumanMessage(convo)]).content
        decision = parse_route(raw)
    except Exception:  # serveur de modèles indisponible : les règles de secours prennent le relais
        log.warning("Routeur indisponible, routage de secours", exc_info=True)
    if decision is None:
        # Harness : sortie absente ou invalide, la route est choisie par des règles (visible dans la trace)
        route = _heuristic_route(state["messages"][-1].content)
        tracing.record_guardrail(GUARDRAIL_ROUTE, raw, route, ROUTE_FALLBACK_NOTICE.details)
        return {"route": route, "route_secours": True}
    return {"route": decision.route, "route_secours": False}


def off_topic(state: State) -> dict:
    return {"messages": [AIMessage(OFF_TOPIC)]}


# Agents construits avec create_agent (server/agents/harness.py) : chaque nœud est un sous-graphe « model <-> tools »
AGENTS = {"agent_info", "agent_demarches", "agent_editorial"}


def build_graph():
    g, model = StateGraph(State), llm()
    g.add_node("routeur", router)
    g.add_node("agent_info", info_agent(model, INFO_PROMPT))
    g.add_node("agent_demarches", demarches_agent(model, DEMARCHES_PROMPT))
    g.add_node("agent_editorial", editorial_agent(model, EDITORIAL_PROMPT))
    g.add_node("hors_sujet", off_topic)

    g.add_conditional_edges(START, lambda s: "agent_editorial" if s.get("mode") == "editorial" else "routeur",
                            ["agent_editorial", "routeur"])
    g.add_conditional_edges("routeur", lambda s: {"info": "agent_info", "demarche": "agent_demarches"}
                            .get(s["route"], "hors_sujet"), ["agent_info", "agent_demarches", "hors_sujet"])
    for node in (*AGENTS, "hors_sujet"):
        g.add_edge(node, END)
    return g.compile(checkpointer=MemorySaver())


@dataclass(frozen=True)
class TurnResult:
    answer: str
    trace_id: str | None = None  # trace Langfuse du tour (None si la traçabilité est désactivée)


def _step_name(namespace: tuple[str, ...], node: str) -> str | None:
    """Nom d'étape affiché (SSE, ligne de commande) pour une mise à jour du flux. Dans le sous-graphe d'un agent,
    « model » prend le nom de l'agent (agent_info) et « tools » celui de ses outils (outils_info).
    None pour la sortie complète d'un sous-graphe : ses messages ont déjà été vus étape par étape."""
    if not namespace:
        return None if node in AGENTS else node
    agent = namespace[0].split(":")[0]
    return agent.replace("agent_", "outils_") if node == "tools" else agent


def run_turn_traced(graph, question: str, mode: str, thread_id: str, on_event=None) -> TurnResult:
    """Exécute un tour de conversation, tracé dans Langfuse si activé ;
    on_event(node, message) reçoit chaque étape pour la trace affichée à l'écran."""
    with tracing.trace_turn(question, mode, thread_id) as trace:
        cfg = {"configurable": {"thread_id": f"{mode}-{thread_id}"}, "recursion_limit": 20}
        if trace.callbacks:
            cfg["callbacks"] = trace.callbacks
        answer = ""
        for namespace, update in graph.stream({"messages": [HumanMessage(question)], "mode": mode}, cfg,
                                              stream_mode="updates", subgraphs=True):
            for node, payload in update.items():
                node = _step_name(namespace, node)
                if not payload or node is None:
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
