"""Outils du copilote éditorial : contenus anciens, sources contradictoires, audit d'une page."""
from __future__ import annotations

import re

from langchain_core.tools import tool

from ..core import config
from ..core.fr_dates import effective_dates, long_date
from ..knowledge import index
from ..knowledge.nodes import all_nodes, find_node, plain
from . import schemas as S


@tool(args_schema=S.StaleContentArgs)
def list_stale_content(months: int | None = None) -> str:
    """Liste les contenus du site non mis à jour depuis plus de `months` mois (par défaut, le seuil de la
    politique éditoriale), puis, dans une section à part, les contenus sans meta description (SEO)."""
    months = months or config.STALE_MONTHS
    stale, no_meta = [], []
    for n in sorted(all_nodes(), key=lambda n: n.changed):
        label = f"- {n.title} ({index.TYPE_LABELS[n.bundle]}, {n.url}"
        if (age := (config.TODAY - n.changed).days // 30) >= months:
            stale.append(f"{label}, modifié le {n.changed}) : {age} mois")
        if n.meta_description is not None and not n.meta_description.strip():
            no_meta.append(f"{label})")
    # Deux sections séparées par le code : avec une seule liste mêlant les deux constats, Gemma 4 présentait les
    # contenus sans meta description comme « non mis à jour depuis plus de 24 mois mais absents de la liste »
    origin = "demandé" if months != config.STALE_MONTHS else "politique éditoriale du site"
    return (f"Seuil d'ancienneté appliqué : {months} mois ({origin}).\n\n"
            f"1. Contenus non mis à jour depuis plus de {months} mois ({len(stale)}) :\n"
            + ("\n".join(stale) or "Aucun.")
            + f"\n\n2. Contenus sans meta description, quelle que soit leur date de mise à jour ({len(no_meta)}) :\n"
            + ("\n".join(no_meta) or "Aucun.")
            + "\n\nLa section 2 ne dépend pas du seuil : ne la présente pas comme une liste de contenus anciens.")


@tool(args_schema=S.CompareSourcesArgs)
def compare_sources(topic: str) -> str:
    """Rassemble tout ce que le site dit sur un sujet (tarifs, horaires, délais...), regroupé par contenu
    et trié du plus récent au plus ancien, pour repérer les informations contradictoires. Un sujet par appel ;
    un sujet double (« tarifs du conservatoire et de la carte résident ») est traité comme deux sujets."""
    subjects = _split_subjects(topic)
    if len(subjects) == 1:
        return _compare_one(topic)
    return (f"Sujets distincts, comparés séparément : {' ; '.join(subjects)}. "
            "Ne compare pas les contenus d'un sujet à ceux de l'autre.\n\n"
            + "\n\n".join(f"## Sujet {i} : {s}\n{_compare_one(s)}" for i, s in enumerate(subjects, 1)))


def _split_subjects(topic: str) -> list[str]:
    """« tarifs du conservatoire et de la carte résident » -> [« tarifs du conservatoire »,
    « tarifs de la carte résident »] : le modèle mélangeait les deux sujets dans un seul appel. Seulement si
    chaque partie a ses propres mots caractéristiques : « horaires et tarifs de la piscine » reste un sujet."""
    parts = [p.strip() for p in re.split(r"\s+et\s+", topic) if p.strip()]
    if len(parts) < 2 or not all(_topic_words(p) for p in parts):
        return [topic]
    head = parts[0].split()[0]
    if plain(head) not in GENERIC_TOPIC_WORDS:
        return parts
    # le mot générique du début (« tarifs ») vaut pour chaque sujet : « de la carte résident » -> « tarifs de la... »
    return [parts[0]] + [p if p.split()[0].lower() not in ("de", "du", "des", "d'") and not p.startswith("d'")
                         else f"{head} {p}" for p in parts[1:]]


def _compare_one(topic: str) -> str:
    hits = index.search(topic, k=8)
    by_node: dict[int, list[dict]] = {}
    for h in hits:
        by_node.setdefault(h["nid"], []).append(h)
    groups = sorted(_on_topic(topic, list(by_node.values())), key=lambda hs: hs[0]["changed"], reverse=True)
    if not groups:
        return "Aucun contenu trouvé."
    out = [_chronology(topic, groups, len(by_node) - len(groups))]
    for hs in groups:
        h = hs[0]
        out.append(f"### {h['title']} ({index.TYPE_LABELS[h['bundle']]}, modifié le {h['changed']}, {h['url']})\n"
                   + "\n".join(x["text"].split("\n", 1)[-1] for x in hs))
    return "\n\n".join(out)


# Mots d'un sujet qui ne disent pas de quoi il s'agit : « tarifs de la cantine » se reconnaît à « cantine »
GENERIC_TOPIC_WORDS = {
    "tarif", "tarifs", "prix", "cout", "couts", "montant", "montants", "horaire", "horaires", "delai", "delais",
    "date", "dates", "coherence", "information", "informations", "site", "page", "pages", "contenu", "contenus",
    "ville", "valmont", "seine", "nouveau", "nouveaux", "nouvelle", "nouvelles", "entre", "avec", "pour", "dans",
    "sont", "tous", "toutes"}
# Écart de score sémantique (bge-m3) en deçà duquel un contenu traite du même sujet que le meilleur résultat :
# mesuré sur la démo, les contenus du sujet sont à 0,70-0,78, les contenus voisins mais hors sujet à 0,53-0,60
SAME_TOPIC_MARGIN = 0.08


def _topic_words(topic: str) -> list[str]:
    """Mots qui caractérisent le sujet, sans accents ni marque du pluriel (« médiathèques » -> « mediatheque »)."""
    words = re.findall(r"[a-z0-9]+", plain(topic))
    return [w.rstrip("sx") if len(w) > 4 else w for w in words if len(w) >= 4 and w not in GENERIC_TOPIC_WORDS]


def _on_topic(topic: str, groups: list[list[dict]]) -> list[list[dict]]:
    """Contenus qui traitent vraiment du sujet, parmi les résultats de la recherche (un groupe d'extraits par
    contenu). Un contenu est gardé s'il cite tous les mots caractéristiques du sujet (titre ou extraits), ou si son score
    sémantique est proche du meilleur : une page « Restauration scolaire » reste dans le sujet « cantine » même
    sans le mot. Le reste (piscine ou carte résident pour « tarifs de la cantine ») est écarté : le modèle
    mélangeait ces contenus voisins avec ceux à comparer."""
    if not groups:
        return []
    words = _topic_words(topic)
    best = max(h["score"] for hs in groups for h in hs)
    kept = []
    for hs in groups:
        text = plain(" ".join([hs[0]["title"], *(h["text"] for h in hs)]))
        if (words and all(w in text for w in words)) or max(h["score"] for h in hs) >= best - SAME_TOPIC_MARGIN:
            kept.append(hs)
    return kept


def _chronology(topic: str, groups: list[list[dict]], dropped: int) -> str:
    """Constat calculé par le code, en tête du résultat : combien de contenus traitent du sujet, dans l'ordre
    chronologique. Le modèle n'a plus à comparer les dates (Qwen désignait la page de 2024 comme la plus récente).
    Le constat ne désigne pas de contenu de référence : le plus récent peut parler d'autre chose (un concert du
    conservatoire, pour le sujet « tarifs du conservatoire »)."""
    upcoming = []

    def label(hs):
        h = hs[0]
        text = f"« {h['title']} » ({index.TYPE_LABELS[h['bundle']]}, modifié le {h['changed']})"
        dates = effective_dates(" ".join([h["title"], *(x["text"] for x in hs)]))
        if not dates:
            return text
        if (d := dates[-1]) > config.TODAY:
            upcoming.append(d)
            return (f"{text} ; date d'effet annoncée : {long_date(d, False)}, dans {(d - config.TODAY).days} jours, "
                    "PAS ENCORE EN VIGUEUR")
        return f"{text} ; date d'effet : {long_date(d, False)}, en vigueur"
    lines = [f"Constat (calculé) : {len(groups)} contenu(s) traitent de « {topic} »."]
    if len(groups) == 1:
        lines.append(f"- Seul contenu : {label(groups[0])}. Pas de comparaison possible entre contenus.")
    else:
        lines.append("Du plus récent au plus ancien (en cas de désaccord, une information plus récente annonce "
                     "souvent un changement que les contenus plus anciens n'ont pas repris) :")
        lines += [f"{i}. {label(hs)}" for i, hs in enumerate(groups, 1)]
    if dropped:
        lines.append(f"- {dropped} contenu(s) hors sujet écarté(s) des résultats de la recherche.")
    if upcoming:
        # Constaté avec Qwen : il proposait de remplacer tout de suite le tarif actuel par celui de 2027
        lines.append(f"Changement annoncé, pas encore en vigueur : jusqu'au {long_date(min(upcoming), False)}, "
                     "l'information actuelle reste valable. Correction attendue : annoncer le changement et sa date "
                     "sur les contenus plus anciens, sans remplacer l'information actuelle.")
    return "\n".join(lines)


@tool(args_schema=S.AuditPageArgs)
def audit_page(page: str) -> str:
    """Audit éditorial d'une page (URL, alias ou titre) : fraîcheur, années citées dépassées,
    meta description, phrases longues (lisibilité / FALC). Renvoie aussi le texte complet de la page."""
    n = find_node(page)
    if not n:
        return "Page introuvable."
    text = n.text
    findings = []
    age = (config.TODAY - n.changed).days // 30
    findings.append(f"Dernière mise à jour : {n.changed} (il y a {age} mois)")
    old_years = sorted({int(y) for y in re.findall(r"\b(20\d\d)\b", text) if int(y) < config.TODAY.year})
    if old_years:
        findings.append(f"Années citées potentiellement dépassées : {', '.join(map(str, old_years))}")
    if n.meta_description is not None:
        md = n.meta_description.strip()
        findings.append("Meta description : manquante" if not md else f"Meta description : {len(md)} caractères")
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    long_ones = [s for s in sentences if len(s.split()) > 25]
    findings.append(f"Nombre de mots : {len(text.split())}, phrases de plus de 25 mots : {len(long_ones)}")
    return (f"AUDIT de « {n.title} » ({n.url})\n- " + "\n- ".join(findings)
            + f"\n\nTEXTE DE LA PAGE :\n{text}")
