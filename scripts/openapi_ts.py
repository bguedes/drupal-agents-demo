"""Génère les types TypeScript du site à partir de la description OpenAPI de l'API (modèles Pydantic).

Pourquoi un générateur maison : openapi-typescript s'appuie sur l'API JavaScript du compilateur TypeScript, que
TypeScript 7 (utilisé par le site) n'expose plus. Les schémas de l'API restent simples, et ce module couvre
exactement ce qu'ils utilisent : objets, listes, dictionnaires, énumérations, valeurs nulles, unions, références.
Toute autre construction lève une erreur explicite plutôt que de produire un type faux.
"""
from __future__ import annotations

import json
import re

HEADER = ("// Fichier généré par scripts/export_openapi.py à partir des modèles Pydantic de l'API : ne pas le modifier\n"
          "// à la main. Après une modification d'un modèle : python scripts/export_openapi.py\n")

# Mots-clés purement descriptifs : un schéma qui n'a qu'eux accepte n'importe quelle valeur (« unknown »)
ANNOTATIONS = {"title", "description", "default", "examples", "deprecated", "readOnly", "writeOnly"}
PRIMITIVES = {"string": "string", "integer": "number", "number": "number", "boolean": "boolean", "null": "null"}
IDENTIFIER = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]*$")


class UnsupportedSchema(ValueError):
    """Construction OpenAPI non prise en charge : à ajouter ici, explicitement."""


def _ref_name(ref: str) -> str:
    prefix = "#/components/schemas/"
    if not ref.startswith(prefix):
        raise UnsupportedSchema(f"référence externe non prise en charge : {ref}")
    return ref[len(prefix):]


def _union(parts: list[str]) -> str:
    unique = list(dict.fromkeys(parts))
    return " | ".join(unique) if unique else "never"


def ts_type(schema: dict) -> str:
    """Type TypeScript d'un schéma JSON (hors objets nommés, traités par interface())."""
    if "$ref" in schema:
        return _ref_name(schema["$ref"])
    if "const" in schema:
        return json.dumps(schema["const"], ensure_ascii=False)
    if "enum" in schema:
        return _union([json.dumps(v, ensure_ascii=False) for v in schema["enum"]])
    for key in ("anyOf", "oneOf"):
        if key in schema:
            return _union([ts_type(s) for s in schema[key]])
    kind = schema.get("type")
    if isinstance(kind, list):
        return _union([ts_type({**schema, "type": k}) for k in kind])
    if kind in PRIMITIVES:
        return PRIMITIVES[kind]
    if kind == "array":
        item = ts_type(schema.get("items", {})) if schema.get("items") else "unknown"
        return f"({item})[]" if " | " in item else f"{item}[]"
    if kind == "object" or (kind is None and ("properties" in schema or "additionalProperties" in schema)):
        if schema.get("properties"):
            return "{ " + "; ".join(_members(schema)) + " }"
        extra = schema.get("additionalProperties", True)
        value = "unknown" if extra in (True, {}) else ts_type(extra)
        return f"Record<string, {value}>"
    if set(schema) <= ANNOTATIONS:
        return "unknown"
    raise UnsupportedSchema(f"schéma non pris en charge : {json.dumps(schema, ensure_ascii=False)[:200]}")


def _key(name: str) -> str:
    return name if IDENTIFIER.match(name) else json.dumps(name)


def _members(schema: dict) -> list[str]:
    required = set(schema.get("required", []))
    return [f"{_key(name)}{'' if name in required else '?'}: {ts_type(prop)}"
            for name, prop in schema.get("properties", {}).items()]


def _doc(text: str | None, indent: str = "") -> str:
    if not text:
        return ""
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    if len(lines) == 1:
        return f"{indent}/** {lines[0]} */\n"
    return f"{indent}/**\n" + "".join(f"{indent} * {line}\n" for line in lines) + f"{indent} */\n"


def declaration(name: str, schema: dict) -> str:
    """Déclaration exportée : interface pour un objet, alias de type sinon."""
    doc = _doc(schema.get("description"))
    if schema.get("type") == "object" and schema.get("properties"):
        required = set(schema.get("required", []))
        body = "".join(
            _doc(prop.get("description"), "  ")
            + f"  {_key(field)}{'' if field in required else '?'}: {ts_type(prop)}\n"
            for field, prop in schema["properties"].items())
        return f"{doc}export interface {name} {{\n{body}}}\n"
    return f"{doc}export type {name} = {ts_type(schema)}\n"


def to_typescript(openapi: dict) -> str:
    """Un fichier TypeScript : une déclaration par schéma de components.schemas, par ordre alphabétique."""
    schemas = openapi.get("components", {}).get("schemas", {})
    return HEADER + "".join("\n" + declaration(name, schemas[name]) for name in sorted(schemas))
