"""Contrat entre l'API et le site : description OpenAPI et types TypeScript générés à partir des modèles Pydantic."""
import json

import pytest

from scripts import export_openapi
from scripts.openapi_ts import UnsupportedSchema, declaration, to_typescript, ts_type


def test_generated_files_are_up_to_date():
    for path, expected in export_openapi.generated_files().items():
        assert path.read_text(encoding="utf-8") == expected, (
            f"{path.name} n'est plus à jour : lancez python scripts/export_openapi.py, puis npm run typecheck "
            "dans frontend/ et corrigez ce que signale le compilateur TypeScript.")


def test_sse_events_are_published_for_the_front():
    schemas = export_openapi.openapi()["components"]["schemas"]
    for name in ("StartEvent", "RouteEvent", "ToolCallEvent", "ToolResultEvent", "GuardrailEvent", "AnswerEvent",
                 "ErrorEvent"):
        assert name in schemas
    assert schemas["RouteEvent"]["properties"]["route"]["enum"] == ["info", "demarche", "hors_sujet"]


def test_typescript_types_match_pydantic_models():
    ts = to_typescript(export_openapi.openapi())
    assert "export interface TeaserOut {" in ts
    assert '  bundle: "page" | "article" | "faq" | "evenement" | "publication"\n' in ts
    assert "  date_start: string | null\n" in ts  # date facultative mais toujours envoyée
    assert "  content?: string | null\n" in ts  # contenu d'outil : console interne seulement
    assert "  details: string | string[]\n" in ts
    assert "  args: Record<string, unknown>\n" in ts


@pytest.mark.parametrize("schema, expected", [
    ({"type": "string", "format": "date"}, "string"),
    ({"anyOf": [{"type": "integer"}, {"type": "null"}]}, "number | null"),
    ({"type": "array", "items": {"$ref": "#/components/schemas/A"}}, "A[]"),
    ({"type": "array", "items": {"anyOf": [{"type": "string"}, {"type": "null"}]}}, "(string | null)[]"),
    ({"enum": ["a", "b"]}, '"a" | "b"'),
    ({"const": "x"}, '"x"'),
    ({"type": "object", "additionalProperties": {"type": "integer"}}, "Record<string, number>"),
    ({"type": "object", "properties": {"a-b": {"type": "string"}}, "required": []}, '{ "a-b"?: string }'),
    ({}, "unknown"),
    ({"title": "Input"}, "unknown"),
])
def test_ts_type(schema, expected):
    assert ts_type(schema) == expected


def test_declaration_keeps_descriptions_and_optional_fields():
    out = declaration("Ex", {"type": "object", "description": "Un exemple.", "required": ["a"],
                             "properties": {"a": {"type": "string"}, "b": {"type": "boolean"}}})
    assert out == "/** Un exemple. */\nexport interface Ex {\n  a: string\n  b?: boolean\n}\n"


def test_unsupported_schema_fails_loudly():
    with pytest.raises(UnsupportedSchema):
        ts_type({"type": "string", "$ref": "autre.json#/X"})
    with pytest.raises(UnsupportedSchema):
        ts_type({"not": {"type": "string"}})


def test_openapi_file_is_valid_json():
    assert json.loads(export_openapi.OPENAPI_FILE.read_text(encoding="utf-8"))["openapi"].startswith("3.")
