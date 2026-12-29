"""Évaluation des agents avec le vrai modèle : 21 conversations de référence, notées dans Langfuse.

    ./run.sh eval                              toutes les questions (une dizaine de minutes avec un modèle local)
    ./run.sh eval hors-sujet suivi-demande     quelques questions seulement
    ./run.sh eval --nom "gemma, prompt v2"     nomme l'exécution, pour comparer deux versions dans Langfuse
    ./run.sh eval --local                      sans Langfuse : résultats dans le terminal seulement

Le jeu est dans evals/questions.json, recopié dans Langfuse à chaque exécution (Datasets > valmont-reference). Chaque
exécution y devient une expérience : une trace complète par question, avec ses scores.

Scores, tous calculés par du code (un petit modèle local serait un juge peu fiable de ses propres réponses) :
  route      la route choisie par le routeur est la bonne ;
  faits      part des faits attendus présents dans la réponse ;
  sources    part des pages attendues citées dans la réponse ;
  outils     les outils attendus ont abouti, aucun outil interdit n'a abouti ;
  interdits  la réponse ne contient aucun texte interdit ;
  reussite   tous les scores précédents sont au maximum ;
  garde_fous nombre de garde-fous qui ont corrigé le modèle (information : n'entre pas dans la réussite).
Route, outils et réponse sont ceux du dernier tour de la conversation.

Conditions fixes, pour comparer deux exécutions : contenus de data/jsonapi, index en mémoire, date du 22/12/2026,
CRM temporaire remis à zéro à chaque question. Ni le Drupal ni le CRM de la démo ne sont lus ou modifiés.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

QUESTIONS = ROOT / "evals" / "questions.json"
DATASET = "valmont-reference"
FIXED_ENV = {"TODAY": "2026-12-22", "DRUPAL_BASE_URL": "", "VECTOR_DB_URL": "", "STALE_MONTHS": "12",
             "SITE_URL": "https://www.valmont-sur-seine.fr"}


def load_cases(ids: list[str] | None = None) -> list[dict]:
    cases = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    if unknown := set(ids or ()) - {c["id"] for c in cases}:
        raise SystemExit(f"Question inconnue : {', '.join(sorted(unknown))}")
    return [c for c in cases if not ids or c["id"] in ids]


# ---------------------------------------------------------------- scores

def normalize(text: str) -> str:
    """Efface ce qui ne change pas le sens : accents, casse, gras Markdown, « 3,80 € » / « 3,80 euros », « 8 h 30 »."""
    text = unicodedata.normalize("NFKD", text.lower().replace("€", " euros").replace("’", "'"))
    text = "".join(c for c in text if not unicodedata.combining(c)).replace("*", "")
    text = re.sub(r"\s+", " ", text)
    return re.sub(r"(\d) ?h ?(?=\d|\b)", r"\1h", text)


def contains(answer: str, expected: str) -> bool:
    """Texte présent, sans confondre « 20 euros » et « 120 euros »."""
    return bool(re.search(r"(?<!\d)(?<!\d,)" + re.escape(normalize(expected)) + r"(?!\d)", normalize(answer)))


def cites(answer: str, path: str) -> bool:
    return bool(re.search(re.escape(path) + r"(?![\w/-])", answer))


def _share(answer: str, groups: list[list[str]], found) -> tuple[float, str]:
    """Part des groupes satisfaits (une variante suffit par groupe), et ce qui manque."""
    missing = [" ou ".join(g) for g in groups if not any(found(answer, variant) for variant in g)]
    return round(1 - len(missing) / len(groups), 2), f"absent : {' ; '.join(missing)}" if missing else ""


def score(output: dict, expected: dict) -> dict[str, tuple[float, str]]:
    """Scores d'une question : {nom: (valeur de 0 à 1, commentaire)}. Seuls les critères renseignés sont notés."""
    answer, scores = output["reponse"], {}
    if "route" in expected:
        ok = output["route"] == expected["route"]
        scores["route"] = (float(ok), "" if ok else f"{output['route']} au lieu de {expected['route']}")
    if "faits" in expected:
        scores["faits"] = _share(answer, expected["faits"], contains)
    if "sources" in expected:
        scores["sources"] = _share(answer, expected["sources"], cites)
    if "outils" in expected or "outils_interdits" in expected:
        problems = [f"non appelé : {t}" for t in expected.get("outils", []) if t not in output["outils"]] + \
                   [f"interdit : {t}" for t in expected.get("outils_interdits", []) if t in output["outils"]]
        scores["outils"] = (float(not problems), " ; ".join(problems))
    if "interdits" in expected:
        said = [t for t in expected["interdits"] if normalize(t) in normalize(answer)]
        scores["interdits"] = (float(not said), " ; ".join(said))
    failed = [name for name, (value, _) in scores.items() if value < 1]
    if output.get("erreur"):
        failed.append(f"erreur : {output['erreur']}")
    scores["reussite"] = (float(not failed), ", ".join(failed))
    return scores


# ---------------------------------------------------------------- exécution

def play(graph, case: dict) -> dict:
    """Joue la conversation avec les vrais agents, sur un CRM neuf ; renvoie ce qui s'est passé au dernier tour."""
    from langchain_core.messages import ToolMessage

    from server.core import config
    from server.agents.graph import run_turn_traced
    from server.agents.guardrails import GuardrailNotice, guardrails_of
    from server.core.guardrail_names import INFO_GUARDRAILS
    result = {"reponse": "", "route": None, "outils": [], "garde_fous": []}

    def on_event(_node, item):
        if isinstance(item, str):
            result["route"] = item
        elif isinstance(item, GuardrailNotice):
            result["garde_fous"].append(item.name)
        else:
            if isinstance(item, ToolMessage) and item.status != "error":
                result["outils"].append(item.name)
            result["garde_fous"] += [g for g in guardrails_of(item) if g not in INFO_GUARDRAILS]

    thread, crm = uuid.uuid4().hex, config.CRM_FILE
    with tempfile.TemporaryDirectory() as folder:
        config.CRM_FILE = Path(folder) / "demandes.json"
        try:
            for question in case["tours"]:
                result.update(reponse="", route=None, outils=[])
                result["reponse"] = run_turn_traced(graph, question, case["mode"], thread, on_event=on_event).answer
        except Exception as exc:  # une question en échec est notée 0, les suivantes sont jouées
            result["erreur"] = f"{type(exc).__name__}: {exc}"[:300]
        finally:
            config.CRM_FILE = crm
    return result


def report(name: str, output: dict, expected: dict, seconds: float | None = None) -> dict[str, tuple[float, str]]:
    scores = score(output, expected)
    problems = "" if scores["reussite"][0] else " | ".join(
        f"{k} {c}" for k, (v, c) in scores.items() if v < 1 and k != "reussite") or scores["reussite"][1]
    guardrails = f"  [{', '.join(output['garde_fous'])}]" if output["garde_fous"] else ""
    print(f"{'✔' if scores['reussite'][0] else '✘'} {name}" + (f" ({seconds:.0f} s)" if seconds is not None else "")
          + guardrails + (f"\n    {problems}" if problems else ""), flush=True)
    return scores


def averages(all_scores: list[dict]) -> dict[str, float]:
    names = dict.fromkeys(n for s in all_scores for n in s)
    return {n: round(sum(v) / len(v), 3) for n in names if (v := [s[n][0] for s in all_scores if n in s])}


def sync_dataset(lf, cases: list[dict], prune: bool):
    """Recopie evals/questions.json dans Langfuse (mêmes identifiants : mise à jour, pas de doublon). Une question
    retirée du fichier est archivée."""
    from langfuse.api import DatasetStatus
    lf.create_dataset(name=DATASET, description="Conversations de référence (source : evals/questions.json)")
    for case in cases:
        lf.create_dataset_item(dataset_name=DATASET, id=f"{DATASET}-{case['id']}",
                               input={"mode": case["mode"], "tours": case["tours"]}, expected_output=case["attendu"],
                               metadata={"id": case["id"], "verifie": case["verifie"]}, status=DatasetStatus.ACTIVE)
    dataset = lf.get_dataset(DATASET)
    known = {f"{DATASET}-{c['id']}" for c in cases}
    if prune:
        for item in dataset.items:
            if item.id not in known:
                lf.create_dataset_item(dataset_name=DATASET, id=item.id, status=DatasetStatus.ARCHIVED)
    dataset.items = [item for item in dataset.items if item.id in known]
    return dataset


def run_in_langfuse(graph, cases: list[dict], complete: bool, name: str | None) -> dict[str, float]:
    from langfuse import Evaluation

    from server.core import config, tracing
    lf, all_scores = tracing.client(), []

    def task(*, item, **_):
        return play(graph, item.input)

    def evaluate(*, output, expected_output, metadata, **_):
        scores = report(metadata["id"], output, expected_output)
        all_scores.append(scores)
        return [Evaluation(name=n, value=v, comment=c or None, data_type="NUMERIC") for n, (v, c) in scores.items()] + \
            [Evaluation(name="garde_fous", value=len(output["garde_fous"]), data_type="NUMERIC",
                        comment=", ".join(output["garde_fous"]) or None)]

    def evaluate_run(**_):
        return [Evaluation(name=f"moyenne_{n}", value=v, data_type="NUMERIC") for n, v in averages(all_scores).items()]

    result = sync_dataset(lf, cases, complete).run_experiment(
        name=DATASET, run_name=name or f"{config.LLM_MODEL} {time.strftime('%Y-%m-%d %H:%M:%S')}",
        description=f"{len(cases)} question(s), modèle {config.LLM_MODEL}", task=task, evaluators=[evaluate],
        run_evaluators=[evaluate_run], metadata={"modele": config.LLM_MODEL, "date_fixe": FIXED_ENV["TODAY"]},
        max_concurrency=1)  # un seul modèle local : les questions passent une par une
    tracing.flush()
    if url := result.experiment_url:
        print(f"\nDans Langfuse : {url}")
    return averages(all_scores)


def run_locally(graph, cases: list[dict]) -> dict[str, float]:
    all_scores = []
    for case in cases:
        start = time.time()
        output = play(graph, case)
        all_scores.append(report(case["id"], output, case["attendu"], time.time() - start))
    return averages(all_scores)


def main() -> None:
    parser = argparse.ArgumentParser(description="Évalue les agents sur evals/questions.json.")
    parser.add_argument("ids", nargs="*", help="identifiants des questions à jouer (toutes par défaut)")
    parser.add_argument("--nom", help="nom de l'exécution dans Langfuse")
    parser.add_argument("--local", action="store_true", help="sans Langfuse")
    args = parser.parse_args()
    cases = [{"mode": "citoyen", **c} for c in load_cases(args.ids)]
    os.environ.update(FIXED_ENV)  # avant l'import de server.core.config, qui lit ces variables
    from server.core import config, tracing
    if args.local:
        config.LANGFUSE_PUBLIC_KEY = config.LANGFUSE_SECRET_KEY = ""
    elif not tracing.enabled():
        raise SystemExit("Clés Langfuse absentes de .env : lancez python3 scripts/init_env.py, ou ajoutez --local.")
    elif not tracing.client().auth_check():
        raise SystemExit(f"Langfuse refuse les clés de .env ({config.LANGFUSE_BASE_URL}).")
    from server.agents.graph import build_graph
    print(f"{len(cases)} question(s), modèle {config.LLM_MODEL}\n")
    graph = build_graph()
    means = run_locally(graph, cases) if args.local else run_in_langfuse(graph, cases, not args.ids, args.nom)
    print("\nMoyennes : " + ", ".join(f"{n} {v:.0%}" for n, v in means.items()))


if __name__ == "__main__":
    main()
