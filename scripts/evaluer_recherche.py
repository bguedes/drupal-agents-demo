"""Évaluation de la recherche seule : 20 requêtes annotées, sans modèle de chat (seulement les embeddings).

    ./run.sh eval-recherche                       toutes les requêtes
    ./run.sh eval-recherche pacs-cerfa            une ou plusieurs requêtes
    ./run.sh eval-recherche --detail              montre aussi les pages trouvées, dans l'ordre

Complète scripts/evaluer.py, qui note la réponse finale : si une réponse est mauvaise, on sait ici si la bonne page
était au moins parmi les extraits donnés au modèle.

Le jeu est dans evals/recherche.json. Chaque page utile y porte une note :
  3  elle répond à la question, avec une information à jour ;
  2  elle est utile pour compléter la réponse ;
  1  elle est sur le sujet, mais périmée ou contredite par une page plus récente.
Une page absente du jeu vaut 0.

Métriques, sur les K = 6 extraits que l'outil search_site donne au modèle, ramenés à leurs pages (une page = un rang) :
  recall  part des pages notées 2 ou 3 qui ont été trouvées ;
  mrr     1 / rang de la première page notée 2 ou 3 (la moyenne sur les requêtes donne le MRR) ;
  ndcg    qualité de l'ordre : 1 si les pages les mieux notées sont en tête.

Conditions fixes, les mêmes que scripts/evaluer.py : contenus de data/jsonapi, index en mémoire. On mesure la recherche
brute : ni la reformulation de la question par le modèle, ni les actualités ajoutées par « actualite_plus_recente ».
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from math import log2

from evaluer import FIXED_ENV, ROOT  # ajoute aussi la racine du dépôt à sys.path

QUERIES = ROOT / "evals" / "recherche.json"
K = 6  # nombre d'extraits demandés par search_site (un test vérifie que les deux valeurs restent égales)
ANSWERS = 2  # note à partir de laquelle une page sert à répondre


def load_queries(ids: list[str] | None = None) -> list[dict]:
    queries = json.loads(QUERIES.read_text(encoding="utf-8"))
    if unknown := set(ids or ()) - {q["id"] for q in queries}:
        raise SystemExit(f"Requête inconnue : {', '.join(sorted(unknown))}")
    return [q for q in queries if not ids or q["id"] in ids]


# ---------------------------------------------------------------- métriques

def ranked_pages(hits: list[dict], site_url: str) -> list[str]:
    """Pages des extraits trouvés, dans l'ordre, chacune une seule fois (à son meilleur rang)."""
    return list(dict.fromkeys(h["url"].removeprefix(site_url) for h in hits))


def _dcg(notes: list[int]) -> float:
    """Somme des notes, divisées par un facteur qui grandit avec le rang : une bonne page compte moins si elle est loin."""
    return sum(note / log2(rank + 1) for rank, note in enumerate(notes, 1))


def metrics(pages: list[str], notes: dict[str, int]) -> dict[str, float]:
    """Métriques d'une requête ; `notes` contient au moins une page notée ANSWERS ou plus."""
    useful = {page for page, note in notes.items() if note >= ANSWERS}
    ideal = sorted(notes.values(), reverse=True)[:K]
    return {
        "recall": len(useful & set(pages)) / len(useful),
        "mrr": next((1 / rank for rank, page in enumerate(pages, 1) if page in useful), 0.0),
        "ndcg": _dcg([notes.get(page, 0) for page in pages]) / _dcg(ideal),
    }


def means(all_scores: list[dict[str, float]]) -> dict[str, float]:
    return {name: sum(s[name] for s in all_scores) / len(all_scores) for name in all_scores[0]}


# ---------------------------------------------------------------- exécution

def _format(scores: dict[str, float]) -> str:
    return "  ".join(f"{name} {value:.2f}" for name, value in scores.items())


def evaluate(queries: list[dict], detail: bool = False) -> list[dict[str, float]]:
    from server.core import config
    from server.knowledge import index
    all_scores = []
    for q in queries:
        pages = ranked_pages(index.search(q["requete"], k=K), config.SITE_URL)
        scores = metrics(pages, q["pages"])
        all_scores.append(scores)
        print(f"{'✔' if min(scores.values()) > 0.999 else '✘'} {q['id']:<26}{_format(scores)}")
        if missing := [p for p, note in q["pages"].items() if note >= ANSWERS and p not in pages]:
            print(f"    manque : {', '.join(missing)}")
        if detail:
            for rank, page in enumerate(pages, 1):
                print(f"    {rank}. [{q['pages'].get(page, 0)}] {page}")
    return all_scores


def main() -> None:
    parser = argparse.ArgumentParser(description="Évalue la recherche sur evals/recherche.json.")
    parser.add_argument("ids", nargs="*", help="identifiants des requêtes (toutes par défaut)")
    parser.add_argument("--detail", action="store_true", help="affiche les pages trouvées, avec leur note")
    args = parser.parse_args()
    queries = load_queries(args.ids)
    for stream in (sys.stdout, sys.stderr):  # console Windows : accents, ✔ et ✘
        stream.reconfigure(encoding="utf-8")
    os.environ.update(FIXED_ENV)  # avant l'import de server.core.config, qui lit ces variables
    from openai import APIError

    from server.core import config
    print(f"{len(queries)} requête(s), embeddings {config.EMBED_MODEL}, {K} extraits\n")
    try:
        all_scores = evaluate(queries, args.detail)
    except APIError as exc:
        raise SystemExit(f"Le serveur de modèles ({config.LLM_BASE_URL}) n'a pas calculé les embeddings : {exc}")
    print(f"\nMoyennes : {_format(means(all_scores))}")


if __name__ == "__main__":
    main()
