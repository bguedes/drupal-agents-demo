"""Prépare le fichier .env de la démo : copie de .env.example s'il n'existe pas, puis génération des secrets locaux.

    python3 scripts/init_env.py

Les secrets (mots de passe des bases de Langfuse, clés API du projet Langfuse, jeton des routes internes de l'API)
sont tirés au hasard sur la machine et écrits dans .env, qui n'est jamais versionné : aucun secret dans le code ni
dans docker-compose.yml. Une valeur déjà présente n'est jamais remplacée : le script peut être relancé sans risque.
Bibliothèque standard uniquement : il tourne avec le Python du système, avant toute installation.
"""
from __future__ import annotations

import secrets
import shutil
import sys
import uuid
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent

# Hexadécimal pour les mots de passe : aucun caractère à échapper dans une URL de connexion ou une ligne de commande
GENERATED: dict[str, Callable[[], str]] = {
    "LANGFUSE_PUBLIC_KEY": lambda: f"pk-lf-{uuid.uuid4()}",
    "LANGFUSE_SECRET_KEY": lambda: f"sk-lf-{uuid.uuid4()}",
    "LANGFUSE_INIT_USER_PASSWORD": lambda: secrets.token_urlsafe(12),
    "LANGFUSE_NEXTAUTH_SECRET": lambda: secrets.token_hex(32),
    "LANGFUSE_SALT": lambda: secrets.token_hex(32),
    "LANGFUSE_ENCRYPTION_KEY": lambda: secrets.token_hex(32),  # 64 caractères hexadécimaux, exigés par Langfuse
    "LANGFUSE_POSTGRES_PASSWORD": lambda: secrets.token_hex(16),
    "LANGFUSE_CLICKHOUSE_PASSWORD": lambda: secrets.token_hex(16),
    "LANGFUSE_REDIS_PASSWORD": lambda: secrets.token_hex(16),
    "LANGFUSE_MINIO_PASSWORD": lambda: secrets.token_hex(16),
    "API_ADMIN_TOKEN": lambda: secrets.token_urlsafe(24),
    "VECTOR_DB_PASSWORD": lambda: secrets.token_hex(16),
}

HEADER = "\n# --- Secrets locaux générés par scripts/init_env.py (ne pas versionner) ---\n"


def defined_keys(text: str) -> set[str]:
    """Clés déjà renseignées (valeur non vide) ; les lignes commentées ne comptent pas."""
    keys = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        if value.strip("\"'"):
            keys.add(key)
    return keys


def missing_secrets(text: str) -> dict[str, str]:
    """Secrets absents du texte d'un .env, avec une valeur tirée au hasard pour chacun."""
    present = defined_keys(text)
    return {key: make() for key, make in GENERATED.items() if key not in present}


def init_env(env: Path, example: Path) -> list[str]:
    """Crée env depuis example si besoin et y ajoute les secrets manquants. Renvoie les noms ajoutés."""
    if not env.exists():
        if not example.exists():
            raise FileNotFoundError(f"{example.name} introuvable")
        shutil.copyfile(example, env)
    text = env.read_text(encoding="utf-8")
    new = missing_secrets(text)
    if new:
        block = HEADER + "".join(f"{key}={value}\n" for key, value in new.items())
        separator = "" if text.endswith("\n") or not text else "\n"
        with env.open("a", encoding="utf-8", newline="\n") as f:
            f.write(separator + block)
    return list(new)


def main() -> int:
    try:
        added = init_env(ROOT / ".env", ROOT / ".env.example")
    except OSError as exc:
        print(f"Impossible de préparer .env : {exc}", file=sys.stderr)
        return 1
    if added:
        print("Secrets ajoutés à .env : " + ", ".join(added))
    else:
        print(".env est déjà complet : rien à ajouter.")
    print("Connexion à Langfuse (http://localhost:3000) : demo@valmont.test, "
          "mot de passe dans .env (LANGFUSE_INIT_USER_PASSWORD).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
