# Site public de Valmont-sur-Seine (React)

Front React du site fictif de la ville. Il ne parle qu'à l'**API FastAPI** du projet (`server/api/app.py`),
jamais directement à Drupal : l'API lit les contenus Drupal (JSON:API), applique les règles d'affichage
(`server/knowledge/content.py`) et expose l'assistant citoyen.

```
Navigateur ──► React (Vite) ──/api──► FastAPI ──► Drupal (JSON:API)
                                          └──────► agents LangGraph + LLM local (assistant citoyen)
```

## Lancer en développement

Deux terminaux, depuis la racine du projet :

```bash
# 1. API (contenus + assistant) : http://localhost:8000/docs
.venv/bin/uvicorn server.api.app:app --port 8000        # Windows : .venv\Scripts\uvicorn

# 2. Front : http://localhost:5173
cd frontend && npm install && npm run dev
```

Sans `DRUPAL_BASE_URL` dans `.env`, l'API lit l'export local `data/jsonapi` : pas besoin de Drupal pour
travailler sur le front. L'assistant demande le serveur de modèles (LM Studio) ; s'il est arrêté,
le site fonctionne et l'assistant affiche un message d'indisponibilité.

Autre adresse d'API : `API_URL=http://localhost:9000 npm run dev`.

## Points d'API utilisés

| Route | Usage |
|---|---|
| `GET /api/articles?limit=&offset=` | Carrousel, actualités de l'accueil, page Actualités |
| `GET /api/alerts` | Bandeau « Info » (actualités récentes étiquetées travaux, coupure, fermeture…) |
| `GET /api/demarches` | Bloc et page Démarches |
| `GET /api/events?limit=&offset=` | Agenda de l'accueil et page Agenda (événements à venir ou en cours) |
| `GET /api/publications?limit=` | Bloc « À lire » (dernier numéro du magazine) |
| `GET /api/content?alias=/sport/piscine` | Toute page de contenu (route attrape-tout) |
| `POST /api/chat` | Assistant citoyen (`{question, thread_id?}`), réponse en SSE : étapes puis `answer` |
| `POST /api/feedback` | Retour 👍 / 👎 sur une réponse (`{trace_id, positive}`), score Langfuse |

Les types de ces réponses ne sont pas écrits à la main : `src/api/schema.gen.ts` est généré à partir des modèles
Pydantic de l'API (`python scripts/export_openapi.py` à la racine du projet), et `src/api/types.ts` leur donne des
noms lisibles. Une modification côté API qui casse le site est signalée par `npm run typecheck`.

## Contenus factices

En attente d'un équivalent Drupal, dans `src/data/site.ts` : les menus (principal, accès rapides, pied de page).
L'agenda et le magazine viennent de Drupal (types `evenement` et `publication`). Les visuels sont des illustrations SVG par rubrique, à remplacer
par le champ image des contenus quand il existera.

## Qualité

```bash
npm test            # tests (Vitest + Testing Library)
npm run coverage    # couverture
npm run typecheck
npm run build
```
