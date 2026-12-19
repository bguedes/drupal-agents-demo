"""Carte de l'index (scripts/carte_index.py) : projections déterministes, groupes séparés, page sans injection."""
import json
import random

from scripts import carte_index as C


def clusters(n_per=12, dim=16, seed=1):
    """Trois groupes de vecteurs bien séparés, comme trois sujets du site."""
    rng = random.Random(seed)
    centres = [[1.0 if k == c else 0.0 for k in range(dim)] for c in range(3)]
    return [C.normalize([x + rng.gauss(0, 0.08) for x in centres[c]]) for c in range(3) for _ in range(n_per)], n_per


def test_tsne_keeps_groups_apart_and_converges():
    vectors, n_per = clusters()
    sim = C.cosine_matrix(vectors)
    points = C.tsne_2d(sim, C.pca_2d(vectors, random.Random(42)), iterations=400)
    assert all(abs(x) < 1e3 and abs(y) < 1e3 for x, y in points)  # pas de divergence

    def group(c):
        return points[c * n_per:(c + 1) * n_per]

    def centre(ps):
        return sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps)

    def spread(ps):
        cx, cy = centre(ps)
        return max(((p[0] - cx) ** 2 + (p[1] - cy) ** 2) ** 0.5 for p in ps)

    for a in range(3):
        for b in range(a + 1, 3):
            (ax, ay), (bx, by) = centre(group(a)), centre(group(b))
            assert ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5 > spread(group(a)) + spread(group(b))


def test_projections_are_deterministic():
    vectors, _ = clusters()
    first = C.pca_2d(vectors, random.Random(42))
    assert first == C.pca_2d(vectors, random.Random(42))


def test_scale_fits_unit_square():
    pts = C.scale([(-10.0, 0.0), (10.0, 5.0), (0.0, -5.0)])
    assert all(0.0 <= v <= 1.0 for p in pts for v in p)
    assert min(p[0] for p in pts) == 0.0 and max(p[0] for p in pts) == 1.0


def test_page_cannot_be_broken_by_content():
    point = {"id": "1-0", "title": "</script><script>alert(1)</script>", "bundle": "page", "url": "u",
             "changed": "2026-01-01", "service": "", "text": "x", "acp": [0.5, 0.5], "tsne": [0.5, 0.5], "near": []}
    page = C.render([point], 3)
    data = page.split('id="data">', 1)[1].split("</script>", 1)[0]
    assert json.loads(data)[0]["title"] == point["title"]  # les données restent intactes, sans fermer la balise
