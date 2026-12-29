"""Carte en 2D de l'index vectoriel : un point par extrait, une couleur par type de contenu.

    python scripts/carte_index.py                 lit PostgreSQL (localhost:5433, mot de passe dans .env)
    python scripts/carte_index.py --url postgresql://...  -o carte.html

Produit une page HTML autonome (aucune bibliothèque externe), à ouvrir dans un navigateur : survol d'un point pour
lire l'extrait, clic pour voir ses plus proches voisins dans l'espace complet (ce que la recherche ramènerait),
bascule entre deux projections :
  - t-SNE : rapproche les extraits voisins, fait apparaître les groupes de sens (les distances entre groupes
    éloignés ne veulent rien dire) ;
  - ACP : projection linéaire sur les deux axes de plus grande variance, fidèle aux grandes directions mais tassée.
Les calculs sont faits en Python pur (113 extraits : quelques secondes), avec une graine fixe : même carte à chaque
exécution pour un même index.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server.core import config  # noqa: E402  (charge aussi le fichier .env)

DEFAULT_OUT = ROOT / "data" / "carte-index.html"
NEIGHBOURS = 5
EXCERPT_CHARS = 260
TYPE_LABELS = {"page": "Page démarche", "article": "Actualité", "faq": "FAQ", "evenement": "Événement",
               "publication": "Publication"}


# ---------------------------------------------------------------- lecture

def default_url() -> str:
    if config.VECTOR_DB_URL:
        return config.VECTOR_DB_URL
    password = os.getenv("VECTOR_DB_PASSWORD", "")
    if not password:
        raise SystemExit("VECTOR_DB_PASSWORD absent de .env : lancez python scripts/init_env.py, ou passez --url.")
    return f"postgresql://valmont:{password}@localhost:{os.getenv('VECTOR_DB_PORT', '5433')}/agents"


def load_chunks(url: str) -> list[dict]:
    import psycopg
    try:
        with psycopg.connect(url, connect_timeout=10) as conn:
            rows = conn.execute("SELECT id, nid, title, url, bundle, service, changed, texte, embedding::text "
                                "FROM extraits ORDER BY nid, id").fetchall()
    except psycopg.Error as exc:
        raise SystemExit(f"Lecture de l'index impossible ({type(exc).__name__}). La base vectordb est-elle "
                         "démarrée (docker compose up -d vectordb) et l'index construit ?") from exc
    keys = ("id", "nid", "title", "url", "bundle", "service", "changed", "text", "embedding")
    chunks = [dict(zip(keys, row)) for row in rows]
    for c in chunks:
        c["embedding"] = json.loads(c["embedding"])  # format texte de pgvector : [0.1,0.2,...]
        c["changed"] = c["changed"].isoformat()
    return chunks


# ---------------------------------------------------------------- calculs

def normalize(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def cosine_matrix(vectors: list[list[float]]) -> list[list[float]]:
    n = len(vectors)
    sim = [[1.0] * n for _ in range(n)]
    for i in range(n):
        vi = vectors[i]
        for j in range(i + 1, n):
            sim[i][j] = sim[j][i] = sum(a * b for a, b in zip(vi, vectors[j]))
    return sim


def pca_2d(vectors: list[list[float]], rng: random.Random) -> list[tuple[float, float]]:
    """ACP par la matrice de Gram (n x n) et l'itération de la puissance, avec déflation : pas de matrice d x d."""
    n, d = len(vectors), len(vectors[0])
    mean = [sum(v[k] for v in vectors) / n for k in range(d)]
    centred = [[v[k] - mean[k] for k in range(d)] for v in vectors]
    gram = [[sum(a * b for a, b in zip(centred[i], centred[j])) for j in range(n)] for i in range(n)]
    axes = []
    for _ in range(2):
        u = [rng.random() - 0.5 for _ in range(n)]
        for _ in range(300):
            w = [sum(gram[i][j] * u[j] for j in range(n)) for i in range(n)]
            norm = math.sqrt(sum(x * x for x in w)) or 1.0
            u = [x / norm for x in w]
        value = sum(u[i] * sum(gram[i][j] * u[j] for j in range(n)) for i in range(n))
        axes.append([x * math.sqrt(max(value, 0.0)) for x in u])  # coordonnées sur l'axe
        gram = [[gram[i][j] - value * u[i] * u[j] for j in range(n)] for i in range(n)]
    return list(zip(axes[0], axes[1]))


def _affinities(dist2: list[list[float]], perplexity: float) -> list[list[float]]:
    """Probabilités conditionnelles de t-SNE : largeur de noyau ajustée par dichotomie pour chaque point."""
    n, target = len(dist2), math.log(perplexity)
    p = [[0.0] * n for _ in range(n)]
    for i in range(n):
        lo, hi, beta = 0.0, math.inf, 1.0
        for _ in range(60):
            row = [math.exp(-beta * dist2[i][j]) if j != i else 0.0 for j in range(n)]
            total = sum(row) or 1e-12
            entropy = math.log(total) + beta * sum(dist2[i][j] * row[j] for j in range(n)) / total
            if abs(entropy - target) < 1e-5:
                break
            if entropy > target:
                lo, beta = beta, beta * 2 if hi == math.inf else (beta + hi) / 2
            else:
                hi, beta = beta, (beta + lo) / 2
        p[i] = [x / total for x in row]
    return [[(p[i][j] + p[j][i]) / (2 * n) for j in range(n)] for i in range(n)]


def tsne_2d(sim: list[list[float]], init: list[tuple[float, float]], perplexity: float = 12.0,
            iterations: int = 700) -> list[tuple[float, float]]:
    """t-SNE exact (n petit), distance cosinus, initialisé par l'ACP : déterministe."""
    n = len(sim)
    dist2 = [[max(0.0, 2 - 2 * sim[i][j]) for j in range(n)] for i in range(n)]
    p = _affinities(dist2, min(perplexity, (n - 1) / 3))
    sx = math.sqrt(sum(x * x for x, _ in init) / n) or 1.0
    y = [[x / sx * 1e-2, z / sx * 1e-2] for x, z in init]
    velocity = [[0.0, 0.0] for _ in range(n)]
    gains = [[1.0, 1.0] for _ in range(n)]
    rate = max(n / 12 / 4, 50.0)
    for it in range(iterations):
        exaggeration = 12.0 if it < 250 else 1.0
        momentum = 0.5 if it < 250 else 0.8
        q = [[0.0] * n for _ in range(n)]
        total = 0.0
        for i in range(n):
            for j in range(i + 1, n):
                dx, dy = y[i][0] - y[j][0], y[i][1] - y[j][1]
                q[i][j] = q[j][i] = 1.0 / (1.0 + dx * dx + dy * dy)
                total += 2 * q[i][j]
        grads = []  # tous les gradients d'abord, calculés sur les mêmes positions, puis tous les déplacements
        for i in range(n):
            gx = gy = 0.0
            for j in range(n):
                if j != i:
                    force = (exaggeration * p[i][j] - q[i][j] / total) * q[i][j]
                    gx += force * (y[i][0] - y[j][0])
                    gy += force * (y[i][1] - y[j][1])
            grads.append((4 * gx, 4 * gy))
        for i, grad in enumerate(grads):
            for k, g in enumerate(grad):
                # pas adaptatif : il grandit quand le gradient change de signe par rapport au déplacement en cours
                same = (g > 0) == (velocity[i][k] > 0)
                gains[i][k] = max(0.01, gains[i][k] * 0.8 if same else gains[i][k] + 0.2)
                velocity[i][k] = momentum * velocity[i][k] - rate * gains[i][k] * g
                y[i][k] += velocity[i][k]
        mx, my = sum(v[0] for v in y) / n, sum(v[1] for v in y) / n
        y = [[a - mx, b - my] for a, b in y]
    return [(a, b) for a, b in y]


def scale(points: list[tuple[float, float]]) -> list[list[float]]:
    """Ramène les coordonnées dans [0, 1] en gardant les proportions."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    span = max(max(xs) - min(xs), max(ys) - min(ys)) or 1.0
    ox, oy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    return [[round(0.5 + (x - ox) / span, 4), round(0.5 + (y - oy) / span, 4)] for x, y in points]


def build_map(chunks: list[dict]) -> list[dict]:
    rng = random.Random(42)
    vectors = [normalize(c["embedding"]) for c in chunks]
    sim = cosine_matrix(vectors)
    pca = pca_2d(vectors, rng)
    tsne = tsne_2d(sim, pca)
    points = []
    for i, (c, a, t) in enumerate(zip(chunks, scale(pca), scale(tsne))):
        title_line, _, body = c["text"].partition("\n")
        near = sorted((j for j in range(len(chunks)) if j != i), key=lambda j: sim[i][j], reverse=True)[:NEIGHBOURS]
        points.append({"id": c["id"], "title": c["title"], "bundle": c["bundle"], "url": c["url"],
                       "changed": c["changed"], "service": c["service"],
                       "text": (body or title_line).strip()[:EXCERPT_CHARS],
                       "acp": a, "tsne": t, "near": [[j, round(sim[i][j], 3)] for j in near]})
    return points


# ---------------------------------------------------------------- page

PAGE = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Carte de l'index vectoriel</title>
<style>
:root{color-scheme:light dark;--bg:light-dark(#fff8f5,#1c1512);--band:light-dark(#ffe3dc,#261c18);
--ink:light-dark(#1a1817,#f2e8e3);--mute:light-dark(#5b5350,#c2b5af);--card:light-dark(#fff,#2a201c);
--line:light-dark(#e8cfc7,#4a3a33)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
header{background:var(--band);padding:18px 20px}
h1{margin:0 0 4px;font-size:clamp(24px,3vw,34px);line-height:1.1}
header p{margin:0;color:var(--mute);max-width:80ch}
.bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding:12px 20px;border-bottom:1px solid var(--line)}
button,input{font:inherit;min-height:40px;border-radius:999px;border:1px solid var(--line);background:var(--card);
color:var(--ink);padding:6px 14px}
button{cursor:pointer}button[aria-pressed=false]{opacity:.45}
button:focus-visible,input:focus-visible{outline:2px solid currentColor;outline-offset:2px}
.dot{display:inline-block;width:11px;height:11px;border-radius:50%;margin-right:6px;vertical-align:-1px}
input{border-radius:8px;min-width:220px;font-size:16px}
.main{display:grid;grid-template-columns:minmax(0,1fr);gap:16px;padding:16px 20px}
@media(min-width:960px){.main{grid-template-columns:minmax(0,1fr) 340px}}
.plot{background:var(--card);border:1px solid var(--line);border-radius:8px;position:relative}
svg{display:block;width:100%;height:auto}
circle{stroke:var(--card);stroke-width:1.5;cursor:pointer}
circle.dim{opacity:.15}circle.sel{stroke:var(--ink);stroke-width:3}circle.hit{stroke:var(--ink);stroke-width:2.5}
line.link{stroke:var(--ink);stroke-opacity:.5;stroke-width:1.2}
#tip{position:absolute;pointer-events:none;background:var(--ink);color:var(--bg);padding:8px 10px;border-radius:6px;
font-size:13px;max-width:300px;display:none}
aside{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:16px}
aside h2{font-size:18px;margin:0 0 4px}aside .meta{color:var(--mute);font-size:13px;margin:0 0 10px}
aside ol{padding-left:20px;margin:8px 0}aside li{margin:6px 0;cursor:pointer}
aside li:hover{text-decoration:underline}.score{color:var(--mute);font-variant-numeric:tabular-nums}
.note{color:var(--mute);font-size:13px;padding:0 20px 20px}
@media(prefers-reduced-motion:no-preference){circle{transition:cx .5s,cy .5s}}
</style></head><body>
<header><h1>Carte de l'index vectoriel</h1>
<p>__COUNT__ extraits du site de la Ville de Valmont-sur-Seine (site fictif de démonstration), projetés en 2D à partir de leurs vecteurs (__DIM__ dimensions, modèle __MODEL__).
Deux points proches parlent du même sujet. Survolez un point pour lire l'extrait, cliquez pour voir ses plus
proches voisins, ceux que la recherche ramènerait.</p></header>
<div class="bar">
<button type="button" id="v-tsne" aria-pressed="true">t-SNE</button>
<button type="button" id="v-acp" aria-pressed="false">ACP</button>
<span id="chips"></span>
<input id="q" type="search" placeholder="Chercher dans les titres" aria-label="Chercher dans les titres">
</div>
<div class="main"><div class="plot"><svg id="svg" role="img" aria-label="Nuage de points des extraits"></svg>
<div id="tip"></div></div>
<aside id="side"><h2>Aucun extrait choisi</h2><p class="meta">Cliquez sur un point de la carte.</p></aside></div>
<p class="note" id="note"></p>
<script type="application/json" id="data">__DATA__</script>
<script>{
const P=JSON.parse(document.getElementById('data').textContent);
const TYPES=__TYPES__,COL={page:'#0d7680',article:'#c0154f',faq:'#d08700',evenement:'#4b5bd6',publication:'#4f8a2b'};
const NOTES={tsne:"t-SNE rapproche les extraits voisins : les groupes ont un sens, pas les distances entre groupes éloignés.",
acp:"ACP : projection sur les deux directions de plus grande variance ; fidèle aux grandes tendances, mais tassée."};
const svg=document.getElementById('svg'),tip=document.getElementById('tip'),side=document.getElementById('side');
let view='tsne',sel=-1,hidden=new Set(),query='';
const chips=document.getElementById('chips');
for(const [b,label] of Object.entries(TYPES)){const n=P.filter(p=>p.bundle===b).length;if(!n)continue;
const btn=document.createElement('button');btn.type='button';btn.setAttribute('aria-pressed','true');
const dot=document.createElement('span');dot.className='dot';dot.style.background=COL[b];
btn.append(dot,`${label} (${n})`);btn.onclick=()=>{hidden.has(b)?hidden.delete(b):hidden.add(b);
btn.setAttribute('aria-pressed',String(!hidden.has(b)));draw()};chips.append(btn,' ')}
function setView(v){view=v;for(const k of['tsne','acp'])document.getElementById('v-'+k).setAttribute('aria-pressed',String(k===v));
document.getElementById('note').textContent=NOTES[v];draw()}
document.getElementById('v-tsne').onclick=()=>setView('tsne');document.getElementById('v-acp').onclick=()=>setView('acp');
document.getElementById('q').addEventListener('input',e=>{query=e.target.value.trim().toLowerCase();draw()});
const NS='http://www.w3.org/2000/svg';
function el(tag,attrs){const e=document.createElementNS(NS,tag);for(const k in attrs)e.setAttribute(k,attrs[k]);return e}
function draw(){const w=svg.clientWidth||800,h=Math.max(360,Math.min(w*0.72,720)),m=24;
svg.setAttribute('viewBox',`0 0 ${w} ${h}`);svg.replaceChildren();
const s=Math.min(w,h)-2*m,ox=(w-s)/2,oy=(h-s)/2,xy=p=>[ox+p[view][0]*s,oy+p[view][1]*s];
if(sel>=0)for(const [j] of P[sel].near){const [x1,y1]=xy(P[sel]),[x2,y2]=xy(P[j]);svg.append(el('line',{class:'link',x1,y1,x2,y2}))}
P.forEach((p,i)=>{if(hidden.has(p.bundle))return;const [cx,cy]=xy(p);
const hit=query&&p.title.toLowerCase().includes(query),near=sel>=0&&P[sel].near.some(([j])=>j===i);
const c=el('circle',{cx,cy,r:i===sel?9:6.5,fill:COL[p.bundle]||'#888'});
if(i===sel)c.classList.add('sel');else if(hit||near)c.classList.add('hit');else if(query||sel>=0)c.classList.add('dim');
c.addEventListener('pointerenter',()=>{tip.replaceChildren();const b=document.createElement('b');b.textContent=p.title;
tip.append(b,document.createElement('br'),`${TYPES[p.bundle]||p.bundle} · ${p.changed}`,document.createElement('br'),p.text.slice(0,140)+'…');
tip.style.display='block';const r=svg.getBoundingClientRect(),k=r.width/w;
tip.style.left=Math.min(cx*k+12,r.width-310)+'px';tip.style.top=(cy*k+12)+'px'});
c.addEventListener('pointerleave',()=>{tip.style.display='none'});
c.addEventListener('click',()=>{sel=i===sel?-1:i;show();draw()});svg.append(c)})}
function show(){side.replaceChildren();if(sel<0){const h=document.createElement('h2');h.textContent='Aucun extrait choisi';side.append(h);return}
const p=P[sel],h=document.createElement('h2'),meta=document.createElement('p'),txt=document.createElement('p'),
a=document.createElement('a'),t=document.createElement('p'),ol=document.createElement('ol');
h.textContent=p.title;meta.className='meta';meta.textContent=`${TYPES[p.bundle]||p.bundle} · mis à jour le ${p.changed}`+(p.service?` · service ${p.service}`:'');
txt.textContent=p.text+'…';a.href=p.url;a.textContent=p.url;t.innerHTML='<b>Plus proches voisins</b> (similarité cosinus)';
for(const [j,score] of p.near){const li=document.createElement('li'),sc=document.createElement('span');sc.className='score';
sc.textContent=` ${score.toFixed(3)}`;li.append(`${P[j].title} (${TYPES[P[j].bundle]||P[j].bundle})`,sc);
li.onclick=()=>{sel=j;show();draw()};ol.append(li)}side.append(h,meta,txt,a,t,ol)}
new ResizeObserver(draw).observe(svg);setView('tsne');
}</script></body></html>
"""


def render(points: list[dict], dim: int) -> str:
    data = json.dumps(points, ensure_ascii=False).replace("</", "<\\/")  # jamais de </script> dans les données
    return (PAGE.replace("__DATA__", data).replace("__TYPES__", json.dumps(TYPE_LABELS, ensure_ascii=False))
            .replace("__COUNT__", str(len(points))).replace("__DIM__", str(dim))
            .replace("__MODEL__", config.EMBED_MODEL.replace("<", "")))


def main() -> int:
    parser = argparse.ArgumentParser(description="Carte en 2D de l'index vectoriel (page HTML autonome).")
    parser.add_argument("--url", help="URL PostgreSQL (par défaut : VECTOR_DB_URL, ou la base de la démo en local)")
    parser.add_argument("-o", "--out", type=Path, default=DEFAULT_OUT, help=f"fichier produit ({DEFAULT_OUT.name})")
    args = parser.parse_args()
    chunks = load_chunks(args.url or default_url())
    if len(chunks) < 3:
        raise SystemExit("Index vide ou presque : lancez ./run.sh reindex.")
    points = build_map(chunks)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(render(points, len(chunks[0]["embedding"])).encode("utf-8"))
    print(f"Carte de {len(points)} extraits écrite dans {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
