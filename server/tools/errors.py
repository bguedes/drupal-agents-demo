"""Message renvoyé au modèle quand les arguments d'un outil sont refusés.

Les erreurs de Pydantic, en anglais, deviennent des consignes en français que le modèle peut suivre pour se corriger.
"""
from __future__ import annotations

from langgraph.prebuilt.tool_node import ToolInvocationError

from ..core.schemas import EMAIL_PATTERN, REQUEST_NUMBER_PATTERN
from .types import DATE_OR_EMPTY

FORMAT_HINTS = {
    DATE_OR_EMPTY: "une date au format AAAA-MM-JJ, ou une valeur vide",
    EMAIL_PATTERN: "une adresse e-mail valide (demandez-la à l'usager)",
    REQUEST_NUMBER_PATTERN: "un numéro de la forme VLM-2026-0001",
}


def _explain(error: dict) -> str:
    field = ".".join(str(part) for part in error.get("loc", ())) or "arguments"
    kind, ctx = error.get("type", ""), error.get("ctx", {})
    if kind == "literal_error":
        expected = str(ctx.get("expected", "")).replace(" or ", " ou ")  # message Pydantic en anglais
        return f"{field} : valeur non autorisée, choisir parmi {expected}"
    if kind == "string_pattern_mismatch":
        hint = FORMAT_HINTS.get(ctx.get("pattern"), "voir la description de l'outil")
        return f"{field} : format attendu, {hint}"
    if kind == "string_too_short":
        return f"{field} : valeur vide ou trop courte"
    if kind == "missing":
        return f"{field} : argument obligatoire manquant"
    if kind.startswith(("int_", "greater", "less")):
        return f"{field} : nombre invalide ou hors limites"
    return f"{field} : valeur invalide"


def tool_argument_error(error: ToolInvocationError) -> str:
    """Message renvoyé au modèle quand ses arguments sont refusés : il peut corriger et rappeler l'outil.
    L'annotation limite ce gestionnaire aux erreurs d'arguments : les autres erreurs remontent normalement."""
    details = "\n".join(f"- {_explain(e)}" for e in error.source.errors())
    return f"Arguments refusés pour l'outil {error.tool_name} :\n{details}\nCorrigez les arguments et rappelez l'outil."
