"""Écrit la description OpenAPI de l'API et les types TypeScript qui en découlent, pour le site React.

    python scripts/export_openapi.py

Fichiers écrits :
  frontend/openapi.json          description OpenAPI (modèles Pydantic des routes et des événements SSE)
  frontend/src/api/schema.gen.ts types TypeScript générés (scripts/openapi_ts.py), utilisés par src/api/types.ts

Le test tests/test_openapi_export.py échoue si l'un des deux n'est plus à jour : modifier un modèle Pydantic de
l'API oblige à régénérer, et le compilateur TypeScript du site signale alors ce qui casse.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.openapi_ts import to_typescript  # noqa: E402

OPENAPI_FILE = ROOT / "frontend" / "openapi.json"
TYPES_FILE = ROOT / "frontend" / "src" / "api" / "schema.gen.ts"


def openapi() -> dict:
    """Description OpenAPI de l'API (aucun appel réseau : seule la déclaration des routes compte)."""
    os.environ.setdefault("EMBED_MODEL", "fake")
    from server.api.app import app
    return app.openapi()


def generated_files() -> dict[Path, str]:
    """Contenu attendu des fichiers générés, sérialisé de façon stable (clés triées, fins de ligne LF)."""
    spec = openapi()
    return {OPENAPI_FILE: json.dumps(spec, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            TYPES_FILE: to_typescript(spec)}


def main() -> int:
    for path, text in generated_files().items():
        path.write_bytes(text.encode("utf-8"))
        print(f"Écrit : {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
