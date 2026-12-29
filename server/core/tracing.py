"""Traçabilité des agents avec Langfuse (optionnelle).

Activée seulement si LANGFUSE_PUBLIC_KEY et LANGFUSE_SECRET_KEY sont renseignées (fichier .env). Sinon, ou si
Langfuse est injoignable, la démo fonctionne exactement comme avant : la trace n'est jamais un point de panne.

Un tour de conversation = une trace Langfuse :
  - session  = identifiant de conversation (thread_id), pour regrouper les tours d'un même échange ;
  - user     = mode (citoyen / editorial) ;
  - tags     = mode + route choisie par le routeur (info, demarche, hors_sujet) ;
  - metadata = route et garde-fous déclenchés (recherche de repli, liens retirés) ;
  - enfants  = étapes LangGraph, appels LLM et outils, via le callback LangChain de Langfuse, et une observation
               « guardrail » par garde-fou déclenché (record_guardrail), avec l'avant et l'après.
Le retour 👍 / 👎 de l'usager devient un score « retour-usager » sur la trace.

SDK Langfuse v5 (langfuse>=5,<6) : serveur Langfuse 4.59 minimum, Python 3.11 minimum.
"""
from __future__ import annotations

import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache

from . import config
from .guardrail_names import INFO_GUARDRAILS

log = logging.getLogger("valmont.tracing")

TRACE_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
FEEDBACK_SCORE = "retour-usager"
MAX_COMMENT_CHARS = 500


@dataclass
class TurnTrace:
    """Ce que la trace d'un tour expose à l'appelant ; vide (trace_id None) si Langfuse est désactivé."""
    trace_id: str | None = None
    callbacks: list = field(default_factory=list)
    route: str | None = None
    guardrails: list[str] = field(default_factory=list)
    answer: str = ""


def enabled() -> bool:
    return bool(config.LANGFUSE_PUBLIC_KEY and config.LANGFUSE_SECRET_KEY)


@lru_cache(maxsize=1)
def client():
    from langfuse import Langfuse
    return Langfuse(public_key=config.LANGFUSE_PUBLIC_KEY, secret_key=config.LANGFUSE_SECRET_KEY,
                    base_url=config.LANGFUSE_BASE_URL, environment=config.LANGFUSE_ENVIRONMENT)


def _start(question: str, mode: str, thread_id: str):
    """Ouvre l'observation racine du tour ; None si Langfuse est désactivé ou en erreur."""
    if not enabled():
        return None
    try:
        from langfuse import Langfuse, propagate_attributes
        from langfuse.langchain import CallbackHandler
        lf = client()
        # Dans une expérience Langfuse (scripts/evaluer.py), le tour se range dans la trace de la question évaluée
        current = lf.get_current_trace_id()
        trace_id = current or Langfuse.create_trace_id()
        root = lf.start_as_current_observation(as_type="agent", name=f"assistant-{mode}",
                                               trace_context=None if current else {"trace_id": trace_id},
                                               input={"question": question})
        attrs = propagate_attributes(user_id=mode, session_id=thread_id, tags=[mode], trace_name=f"assistant-{mode}")
        return trace_id, root, attrs, CallbackHandler
    except Exception:
        log.warning("Langfuse indisponible : tour non tracé", exc_info=True)
        return None


@contextmanager
def trace_turn(question: str, mode: str, thread_id: str) -> Iterator[TurnTrace]:
    """Trace un tour de conversation. L'appelant passe `t.callbacks` dans la config LangGraph et renseigne
    t.route, t.guardrails et t.answer : ils sont enregistrés sur la trace à la fin du tour."""
    turn = TurnTrace()
    started = _start(question, mode, thread_id)
    if started is None:
        yield turn
        return
    trace_id, root, attrs, handler_cls = started
    from contextlib import ExitStack

    from langfuse import propagate_attributes
    stack = ExitStack()
    try:
        span = stack.enter_context(root)
        stack.enter_context(attrs)
        turn.trace_id, turn.callbacks = trace_id, [handler_cls()]
    except Exception:
        log.warning("Langfuse indisponible : tour non tracé", exc_info=True)
        _close_quietly(stack)
        yield TurnTrace()
        return
    failed = False
    try:
        yield turn
    except Exception as exc:
        failed = True
        span.update(level="ERROR", status_message=f"{type(exc).__name__}: {exc}"[:500])
        raise
    finally:
        _record(span, turn, mode, propagate_attributes, failed)
        _close_quietly(stack)


def _close_quietly(stack) -> None:
    """Ferme la trace ; une erreur de Langfuse à la fermeture ne doit pas masquer la réponse."""
    try:
        stack.close()
    except Exception:
        log.warning("Langfuse : fermeture de la trace impossible", exc_info=True)


def _record(span, turn: TurnTrace, mode: str, propagate_attributes, failed: bool) -> None:
    """Route et garde-fous connus en fin de tour : posés sur l'observation racine (donc sur la trace)."""
    try:
        metadata = {"route": turn.route or "aucune", "garde_fous": ", ".join(turn.guardrails) or "aucun"}
        tags = [mode] + ([turn.route] if turn.route else []) + [f"garde-fou:{g}" for g in turn.guardrails]
        # Langfuse v4 range les tags par observation : ceux de la racine servent au filtre « Trace Tags »
        # (avec « Is Root Observation = True »). L'en-tête de la page d'une trace peut en afficher moins.
        with propagate_attributes(tags=tags, metadata=metadata):  # appliqué à l'observation courante (la racine)
            pass
        if failed:  # le niveau ERROR posé par trace_turn est conservé
            span.update(metadata=metadata)
        else:
            span.update(output={"reponse": turn.answer}, metadata=metadata,
                        level="WARNING" if set(turn.guardrails) - INFO_GUARDRAILS else "DEFAULT")
    except Exception:
        log.warning("Langfuse : métadonnées de fin de tour non enregistrées", exc_info=True)


def record_guardrail(name: str, before, after, details="") -> None:
    """Observation « guardrail » pour un garde-fou déclenché : ce que le modèle a produit (input), ce que le harness
    en a fait (output). Elle se range sous l'étape en cours (model, tools, routeur), car le callback Langfuse place
    chaque étape dans le contexte OpenTelemetry. Sans effet hors d'un tour tracé."""
    if not enabled():
        return
    try:
        from opentelemetry import trace as otel
        if not otel.get_current_span().get_span_context().is_valid:
            return  # hors d'un tour : pas de trace orpheline
        text = details if isinstance(details, str) else " ; ".join(map(str, details))
        client().start_observation(as_type="guardrail", name=name, input=before, output=after,
                                   level="DEFAULT" if name in INFO_GUARDRAILS else "WARNING",
                                   status_message=text[:500] or None).end()
    except Exception:
        log.warning("Langfuse : garde-fou %s non enregistré", name, exc_info=True)


def trace_url(trace_id: str | None) -> str | None:
    """Lien vers la trace, à ouvrir depuis le navigateur (adresse publique, pas celle vue du conteneur)."""
    if not (enabled() and trace_id):
        return None
    try:
        url = client().get_trace_url(trace_id=trace_id)
    except Exception:
        log.warning("Langfuse : lien de trace indisponible", exc_info=True)
        return None
    if url and config.LANGFUSE_PUBLIC_URL:
        url = url.replace(config.LANGFUSE_BASE_URL.rstrip("/"), config.LANGFUSE_PUBLIC_URL.rstrip("/"), 1)
    return url


def record_feedback(trace_id: str, positive: bool, comment: str = "") -> bool:
    """Retour 👍 / 👎 de l'usager -> score booléen sur la trace. Renvoie False si non enregistré."""
    if not (enabled() and TRACE_ID_PATTERN.match(trace_id or "")):
        return False
    try:
        client().create_score(trace_id=trace_id, name=FEEDBACK_SCORE, value=1 if positive else 0,
                              data_type="BOOLEAN", comment=comment[:MAX_COMMENT_CHARS] or None,
                              score_id=f"{trace_id}-{FEEDBACK_SCORE}")  # un seul retour par réponse (le dernier gagne)
        return True
    except Exception:
        log.warning("Langfuse : retour usager non enregistré", exc_info=True)
        return False


def flush() -> None:
    if enabled():
        try:
            client().flush()
        except Exception:
            log.warning("Langfuse : envoi des traces en attente impossible", exc_info=True)
