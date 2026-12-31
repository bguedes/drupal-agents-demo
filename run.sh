#!/usr/bin/env bash
# Lancement de la démo SANS Docker (macOS ou Linux).
#   ./run.sh setup   : environnement Python + index
#   ./run.sh cli ... : ligne de commande
#   ./run.sh api     : API du site public (contenus + assistant) sur le port 8000 (commande par défaut)
#   ./run.sh reindex : relit Drupal et reconstruit l'index de l'API en marche (Docker ou non)
#   ./run.sh front   : site public React sur le port 5173 (demande ./run.sh api)
#   ./run.sh test    : tests sans LLM
#   ./run.sh eval    : évaluation avec le vrai modèle, scores dans Langfuse (options : scripts/evaluer.py)
#   ./run.sh eval-recherche : évaluation de la recherche seule (Recall, MRR, NDCG), sans modèle de chat
#   ./run.sh carte   : carte en 2D de l'index vectoriel (data/carte-index.html)
#   ./run.sh demo-maire [retirer] : ajoute (ou retire) la page « Le maire et les adjoints » dans le Drupal Docker
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] || python3 scripts/init_env.py
set -a; source .env; set +a
LLM_BASE_URL="${LLM_BASE_URL:-http://localhost:1234/v1}"

check_server() {
  curl -sf "$LLM_BASE_URL/models" >/dev/null \
    || { echo "Le serveur de modèles ne répond pas sur $LLM_BASE_URL (LM Studio : onglet Developer > Start Server)."; exit 1; }
}

case "${1:-api}" in
  setup)
    check_server
    PY=""
    for c in python3.13 python3.12 python3.11 python3; do
      if command -v "$c" >/dev/null && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then PY="$c"; break; fi
    done
    [ -n "$PY" ] || { echo "Python 3.11+ requis : brew install python@3.12"; exit 1; }
    "$PY" -m venv .venv
    .venv/bin/pip install -q --upgrade pip
    .venv/bin/pip install -q -r requirements.txt
    .venv/bin/python -m server.knowledge.index
    echo "Prêt. Lancez : ./run.sh api, puis ./run.sh front"
    ;;
  cli)  check_server; shift; .venv/bin/python -m server.cli "$@" ;;
  carte) shift; .venv/bin/python scripts/carte_index.py "$@" ;;
  api)  check_server; .venv/bin/uvicorn server.api.app:app --port 8000 ;;
  reindex)
    [ -n "${API_ADMIN_TOKEN:-}" ] || { echo "API_ADMIN_TOKEN absent de .env : lancez python3 scripts/init_env.py"; exit 1; }
    curl -sf -X POST -H "Authorization: Bearer $API_ADMIN_TOKEN" "${API_URL:-http://localhost:8000}/api/reindex" \
      && echo " : index reconstruit." || { echo "L'API ne répond pas sur ${API_URL:-http://localhost:8000}."; exit 1; }
    ;;
  front) cd frontend && { [ -d node_modules ] || npm install; } && npm run dev ;;
  test) EMBED_MODEL=fake .venv/bin/python -m pytest tests -q ;;
  eval) check_server; shift; .venv/bin/python scripts/evaluer.py "$@" ;;
  eval-recherche) check_server; shift; .venv/bin/python scripts/evaluer_recherche.py "$@" ;;
  demo-maire)
    # MSYS_NO_PATHCONV : sous Git Bash (Windows), empêche la réécriture des chemins du conteneur
    MSYS_NO_PATHCONV=1 docker compose cp docker/drupal/demo_maire.php drupal:/tmp/demo_maire.php
    MSYS_NO_PATHCONV=1 docker compose exec -T drupal drush php:script /tmp/demo_maire.php -- ${2:-}
    echo "Puis réindexez : ./run.sh reindex"
    ;;
  *) echo "Usage : ./run.sh [setup|api|reindex|cli|front|test|eval|eval-recherche|carte|demo-maire [retirer]]"; exit 1 ;;
esac
