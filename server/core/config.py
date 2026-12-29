"""Configuration centrale, surchargeable par variables d'environnement (fichier .env)."""
import os
from datetime import date
from pathlib import Path

from .fr_dates import long_date

ROOT = Path(__file__).resolve().parents[2]


def parse_env_line(line: str) -> tuple[str, str] | None:
    """« CLE=valeur », avec ou sans guillemets autour de la valeur (comme Docker Compose) ; None si à ignorer."""
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        return None
    key, value = (part.strip() for part in line.split("=", 1))
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    return key, value


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        parsed = parse_env_line(line)
        if parsed:
            os.environ.setdefault(*parsed)


_load_dotenv()

# Serveur de modèles : n'importe quel serveur à l'API compatible OpenAI (LM Studio par défaut ; aussi Ollama via /v1,
# vLLM, llama.cpp, Mistral...). Le chat et les embeddings passent par la même adresse.
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:1234/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "lm-studio")  # un serveur local ignore la clé, mais le client en exige une
LLM_MODEL = os.getenv("LLM_MODEL", "google/gemma-4-12b")
EMBED_MODEL = os.getenv("EMBED_MODEL", "text-embedding-bge-m3")  # "fake" = tests sans serveur de modèles

# Source Drupal : vide = fichiers JSON:API locaux ; sinon URL d'un Drupal exposant /jsonapi
DRUPAL_BASE_URL = os.getenv("DRUPAL_BASE_URL", "")
DRUPAL_BUNDLES = ["page", "article", "faq", "evenement", "publication"]
SITE_URL = os.getenv("SITE_URL", "https://www.valmont-sur-seine.fr")

DATA_DIR = ROOT / "data"
JSONAPI_DIR = DATA_DIR / "jsonapi"
# Index vectoriel : PostgreSQL + pgvector (postgresql://...) ; vide = index en mémoire (tests, lancement sans base)
VECTOR_DB_URL = os.getenv("VECTOR_DB_URL", "")
CRM_FILE = DATA_DIR / "crm" / "demandes.json"

# Date de référence pour l'audit de fraîcheur (par défaut : aujourd'hui)
TODAY = date.fromisoformat(os.getenv("TODAY") or date.today().isoformat())
# Date du jour donnée aux modèles, avec le jour de la semaine : sans lui, « demain » devient un jour au hasard
TODAY_FR = f"{long_date(TODAY)} ({TODAY:%d/%m/%Y})"
# Politique éditoriale : un contenu non mis à jour depuis ce nombre de mois est signalé comme obsolète, sauf si le
# contributeur demande un autre seuil dans sa question
STALE_MONTHS = int(os.getenv("STALE_MONTHS") or 12)

# Traçabilité Langfuse (optionnelle : sans clés, désactivée). Voir server/core/tracing.py.
LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY", "")
LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY", "")
# Adresse vue par l'application (depuis un conteneur : http://host.docker.internal:3000)
LANGFUSE_BASE_URL = os.getenv("LANGFUSE_BASE_URL") or os.getenv("LANGFUSE_HOST") or "http://localhost:3000"
# Adresse des liens de trace ouverts dans le navigateur (vide = LANGFUSE_BASE_URL)
LANGFUSE_PUBLIC_URL = os.getenv("LANGFUSE_PUBLIC_URL", "")
LANGFUSE_ENVIRONMENT = os.getenv("LANGFUSE_ENVIRONMENT", "demo")
