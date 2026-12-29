"""compare_sources : seuls les contenus du sujet sont gardés, et la chronologie est calculée par le code.

Constaté avec Qwen2.5 14B : sur « Vérifie la cohérence des tarifs de la cantine sur le site », la recherche ramenait
aussi la carte résident, la piscine, l'accueil de loisirs et le conservatoire ; le modèle a conclu que les tarifs
étaient cohérents et désigné la page de 2024 comme la plus récente.
"""
from datetime import date

from server.core import config
from server.knowledge import index
from server.tools import editorial


def _hit(nid, title, text, score, changed, bundle="page"):
    return {"nid": nid, "title": title, "text": f"{title}\n{text}", "score": score, "changed": changed,
            "bundle": bundle, "url": f"http://localhost:8081/n/{nid}"}


NEWS = [_hit(1, "Nouveaux tarifs de la cantine", "Tranche C : 3,80 euros.", 0.73, "2025-12-10", "article")]
# Synonyme : la page ne dit jamais « cantine », elle reste dans le sujet par la proximité sémantique
CANTEEN_PAGE = [_hit(2, "Restauration scolaire", "Tranche C : 3,60 euros.", 0.70, "2024-08-26")]
POOL = [_hit(3, "Piscine municipale", "Entrée adulte : 4 euros.", 0.55, "2026-05-22")]
# Cité par son nom, mais loin sémantiquement : gardé grâce au mot-clé
FAQ = [_hit(4, "Allergies et PAI", "Un panier repas est possible à la cantine.", 0.50, "2025-01-15", "faq")]


def test_topic_words_ignore_generic_words_accents_and_plural():
    assert editorial._topic_words("tarifs de la cantine") == ["cantine"]
    assert editorial._topic_words("Horaires des médiathèques") == ["mediatheque"]
    assert editorial._topic_words("tarif de la carte résident") == ["carte", "resident"]
    assert editorial._topic_words("tarifs") == []


def test_on_topic_keeps_keywords_and_synonyms_drops_neighbours():
    kept = editorial._on_topic("tarifs de la cantine", [NEWS, CANTEEN_PAGE, POOL, FAQ])
    assert [hs[0]["nid"] for hs in kept] == [1, 2, 4]


def test_on_topic_requires_every_topic_word():
    identity = [_hit(5, "Carte d'identité et passeport", "Délai : 3 semaines.", 0.56, "2026-04-10")]
    resident = [_hit(6, "Stationnement : la carte résident", "15 euros par mois.", 0.76, "2025-04-11")]
    kept = editorial._on_topic("tarif de la carte résident", [resident, identity])
    assert [hs[0]["nid"] for hs in kept] == [6]


def test_chronology_lists_contents_from_newest_to_oldest():
    text = editorial._chronology("tarifs de la cantine", [NEWS, FAQ, CANTEEN_PAGE], dropped=1)
    assert text.startswith("Constat (calculé) : 3 contenu(s) traitent de « tarifs de la cantine ».")
    assert "1. « Nouveaux tarifs de la cantine » (Actualité, modifié le 2025-12-10)" in text
    assert "3. « Restauration scolaire » (Page démarche, modifié le 2024-08-26)" in text
    assert "1 contenu(s) hors sujet écarté(s)" in text
    single = editorial._chronology("cantine", [NEWS], dropped=0)
    assert "Seul contenu" in single and "hors sujet" not in single


# Résultats de la recherche avec bge-m3 lors de l'échec constaté (scores mesurés) : les embeddings factices des tests
# ne retrouvent pas l'actualité de 2026, la recherche est donc rejouée telle quelle
BGE_M3_HITS = [
    _hit(10, "Nouveaux tarifs de la cantine à partir de janvier 2026", "Tranche C : 3,80 euros.", 0.731,
         "2025-12-10", "article"),
    _hit(11, "Restauration scolaire et tarifs de la cantine", "Tranche C : 3,60 euros.", 0.716, "2024-08-26"),
    _hit(11, "Restauration scolaire et tarifs de la cantine", "Inscription sur le Portail Famille.", 0.600,
         "2024-08-26"),
    _hit(12, "Accueil de loisirs : mercredis et vacances", "De 3 euros à 18 euros, repas compris.", 0.590,
         "2025-09-01"),
    _hit(13, "Piscine municipale des Tilleuls", "Entrée adulte : 4 euros.", 0.550, "2026-05-22"),
    _hit(14, "Conservatoire de musique et de danse", "180 euros par an.", 0.537, "2025-06-15"),
    _hit(15, "Stationnement : nouveau tarif de la carte résident", "20 euros par mois.", 0.534, "2026-11-05",
         "article"),
]


def test_compare_sources_with_observed_search_results(monkeypatch):
    monkeypatch.setattr(index, "search", lambda topic, k=8: BGE_M3_HITS)
    result = editorial.compare_sources.invoke({"topic": "tarifs de la cantine"})
    constat, _, details = result.partition("\n\n")
    assert constat.startswith("Constat (calculé)")
    news = constat.index("Nouveaux tarifs de la cantine à partir de janvier 2026")
    page = constat.index("Restauration scolaire et tarifs de la cantine")
    assert news < page  # l'actualité de décembre 2025 avant la page d'août 2024
    assert "3,80 euros" in details and "3,60 euros" in details  # les deux grilles à comparer sont fournies
    assert "2 contenu(s) traitent" in constat and "4 contenu(s) hors sujet" in constat
    for neighbour in ("Piscine", "carte résident", "Conservatoire", "Accueil de loisirs"):
        assert neighbour not in result


def test_double_subject_is_split():
    assert editorial._split_subjects("tarifs du conservatoire et de la carte résident") == [
        "tarifs du conservatoire", "tarifs de la carte résident"]
    assert editorial._split_subjects("conservatoire et carte résident") == ["conservatoire", "carte résident"]
    assert editorial._split_subjects("horaires et tarifs de la piscine") == ["horaires et tarifs de la piscine"]
    assert editorial._split_subjects("tarifs de la cantine") == ["tarifs de la cantine"]


def test_double_subject_is_compared_separately(monkeypatch):
    searched = []
    monkeypatch.setattr(index, "search", lambda topic, k=8: searched.append(topic) or BGE_M3_HITS)
    result = editorial.compare_sources.invoke({"topic": "tarifs du conservatoire et de la carte résident"})
    assert searched == ["tarifs du conservatoire", "tarifs de la carte résident"]
    assert result.startswith("Sujets distincts, comparés séparément")
    assert "## Sujet 1 : tarifs du conservatoire" in result and "## Sujet 2 : tarifs de la carte résident" in result


RESIDENT = [  # un groupe d'extraits par contenu
    [_hit(20, "Stationnement : nouveau tarif de la carte résident au 1er janvier 2027",
         "Le tarif passe à 20 euros par mois, à compter du 1er janvier 2027.", 0.78, "2026-11-05", "article")],
    [_hit(21, "Stationnement : la carte résident", "Carte résident : 15 euros par mois.", 0.76, "2025-04-11")],
]


def test_upcoming_change_is_flagged(monkeypatch):
    monkeypatch.setattr(config, "TODAY", date(2026, 12, 20))
    text = editorial._chronology("tarif de la carte résident", RESIDENT, dropped=0)
    assert "date d'effet annoncée : 1er janvier 2027, dans 12 jours, PAS ENCORE EN VIGUEUR" in text
    assert "sans remplacer l'information actuelle" in text


def test_change_already_in_force_is_not_flagged(monkeypatch):
    monkeypatch.setattr(config, "TODAY", date(2027, 2, 1))
    text = editorial._chronology("tarif de la carte résident", RESIDENT, dropped=0)
    assert "date d'effet : 1er janvier 2027, en vigueur" in text and "PAS ENCORE" not in text
