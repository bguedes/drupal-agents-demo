# Guide du code : agents IA sur Drupal

Ce guide explique le code de la démo à quelqu'un qui connaît les systèmes agentiques : boucle ReAct, *tool calling*,
RAG, LangGraph. Il ne réexplique pas ces notions. Il dit ce que fait chaque module, pourquoi il est écrit ainsi,
et où sont les limites. La dernière partie compare cette architecture à une approche plus classique, base de
données et SQL.

Sommaire :

1. [Vue d'ensemble](#1-vue-densemble)
2. [Organisation du code et ordre de lecture](#2-organisation-du-code-et-ordre-de-lecture)
3. [Parcours complet d'une question](#3-parcours-complet-dune-question)
4. [Le graphe LangGraph](#4-le-graphe-langgraph-serveragentsgraphpy)
5. [Les outils](#5-les-outils-servertools)
6. [Les contrats Pydantic](#6-les-contrats-pydantic)
7. [Le harness : garde-fous déterministes](#7-le-harness--garde-fous-déterministes)
8. [La recherche : index vectoriel](#8-la-recherche--index-vectoriel-serverknowledgeindexpy)
9. [La lecture de Drupal](#9-la-lecture-de-drupal-serverknowledgedrupal_clientpy-et-serverknowledgecontentpy)
10. [L'API et le flux SSE](#10-lapi-et-le-flux-sse-serverapiapppy-et-serverapichat_streampy)
11. [La traçabilité avec Langfuse](#11-la-traçabilité-avec-langfuse-servercoretracingpy)
12. [Le site React](#12-le-site-react-frontend)
13. [L'infrastructure Docker](#13-linfrastructure-docker)
14. [La stratégie de test](#14-la-stratégie-de-test)
15. [Comparaison avec une architecture base de données et SQL](#15-comparaison-avec-une-architecture-base-de-données-et-sql)
16. [Limites connues et évolutions pour la production](#16-limites-connues-et-évolutions-pour-la-production)
17. [Questions fréquentes](#17-questions-fréquentes)

---

## 1. Vue d'ensemble

La démo met des agents au-dessus du site Drupal fictif de la Ville de Valmont-sur-Seine. Deux publics :

- **les usagers** (mode citoyen) : un routeur oriente la question vers un agent Info (renseigner à partir des
  contenus du site) ou un agent Démarches (créer ou suivre un signalement dans un CRM simulé) ;
- **les contributeurs du site** (mode éditorial) : un copilote repère les contenus obsolètes, les contradictions
  entre pages, et propose des réécritures.

```mermaid
flowchart LR
    U[Navigateur<br/>site React :8082] -->|REST + SSE| A[API FastAPI :8000]
    C[Ligne de commande<br/>server.cli] --> G
    A --> G[Graphe LangGraph<br/>routeur + 3 agents]
    G -->|tool calling| T[Outils Python]
    T --> I[(PostgreSQL + pgvector<br/>extraits + métadonnées)]
    T --> N[Contenus Drupal<br/>en mémoire]
    T --> CRM[(CRM simulé<br/>fichier JSON)]
    N -->|JSON:API| D[Drupal 11 :8081]
    I -.construit depuis.-> D
    G -->|API compatible OpenAI| L[LM Studio sur l'hôte<br/>Gemma 4 12B + bge-m3]
    G -.callback.-> LF[Langfuse :3000]
```

Les principes de conception se lisent partout dans le code :

1. **Un outil correspond à une source de données ou à une capacité, pas à un type de question.** Trois ou quatre
   outils par agent au maximum : un modèle de 12 à 14 milliards de paramètres choisit mal au-delà.
2. **Les descriptions d'outils guident plus le modèle que le prompt.** Elles disent quand ne pas utiliser l'outil,
   et un résultat vide explique pourquoi et oriente vers le bon outil.
3. **Les faits viennent du code.** Dates, champs structurés, contrôles éditoriaux sont calculés, jamais laissés au
   modèle.
4. **Un harness entoure le modèle.** Des garde-fous déterministes, écrits en middlewares LangChain, corrigent ses
   erreurs connues, et chacun est visible dans la trace.
5. **Tout se teste hors ligne**, avec un LLM simulé et des embeddings factices. La qualité des réponses se mesure à
   part, avec le vrai modèle et des conversations de référence.

## 2. Organisation du code et ordre de lecture

Le serveur est rangé en cinq couches. Une couche n'importe que celles situées en dessous d'elle :
`tests/test_architecture.py` le vérifie. L'arborescence se lit comme le trajet d'une question.

| Couche | Rôle | Contenu |
|---|---|---|
| `server/api/` | **Exposer** | Routes HTTP (`app.py`), contrats (`models.py`), flux SSE (`chat_stream.py`) |
| `server/agents/` | **Décider** | Graphe (`graph.py`), middlewares (`harness.py`), règles des garde-fous (`guardrails.py`) |
| `server/tools/` | **Agir** | Outils par thème, leur répartition entre agents (`catalog.py`), leurs contrats (`schemas.py`, `types.py`, `errors.py`), vérifications sur le site (`site_checks.py`, `related_news.py`) |
| `server/knowledge/` | **Savoir** | Contenus Drupal : lecture (`drupal_client.py`), cache des outils (`nodes.py`), affichage (`content.py`), index (`index.py`, `vector_store.py`) |
| `server/core/` | **Socle** | Configuration, modèles, formats d'échange, dates, traçabilité, noms des garde-fous |

`server/cli.py` est un second point d'entrée, au même niveau que l'API.

### Ordre de lecture conseillé

| Ordre | Fichier | Pourquoi à ce moment |
|---|---|---|
| 1 | `server/agents/graph.py`, `server/agents/harness.py`, `server/agents/guardrails.py` | Le cœur : état, routeur, exécution d'un tour ; agents et middlewares ; règles des garde-fous. |
| 2 | `server/tools/catalog.py`, puis `search.py`, `practical.py`, `crm.py`, `editorial.py` | Ce que les agents peuvent faire, et comment les descriptions orientent le modèle. |
| 3 | `server/tools/schemas.py`, `server/core/schemas.py`, `server/api/models.py` | Les contrats : arguments des outils, routeur, CRM, événements SSE, requêtes et réponses de l'API. Détails : `server/tools/types.py`, `server/tools/errors.py`. |
| 4 | `server/knowledge/index.py` | Le découpage et la recherche sémantique filtrée. |
| 5 | `server/knowledge/drupal_client.py`, `server/knowledge/content.py` | D'où viennent les données et comment elles sont mises en forme. |
| 6 | `server/api/chat_stream.py`, `server/api/app.py` | Comment un tour du graphe devient un flux SSE, et la protection de l'API. |
| 7 | `server/core/tracing.py` | L'observabilité, sans jamais devenir un point de panne. |
| 8 | `frontend/src/api/` | Le client du flux SSE et les types générés. |
| 9 | `tests/`, `evals/questions.json` | Les tests documentent les comportements attendus, garde-fous compris ; le jeu d'évaluation, les réponses attendues du vrai modèle. |

Point d'entrée du serveur : `uvicorn server.api.app:app`, l'objet `app` de `server/api/app.py`.

Modules secondaires : `server/core/config.py` (variables d'environnement, lecture de `.env`), `server/core/llm.py` (fabrique des
modèles), `server/core/fr_dates.py` (dates en français), `server/cli.py` (ligne de commande avec trace).

## 3. Parcours complet d'une question

Exemple : un usager tape « Quels sont les horaires de la médiathèque ? » dans le site.

```mermaid
sequenceDiagram
    participant F as Site React
    participant A as API FastAPI
    participant W as Thread du tour
    participant G as Graphe
    participant L as LLM
    participant O as Outils
    F->>A: POST /api/chat {question, thread_id?}
    A->>A: validation Pydantic, limite de débit, créneau LLM
    A->>W: démarre le tour
    A-->>F: event: start
    W->>G: graph.stream(..., stream_mode="updates", subgraphs=True)
    G->>L: routeur (sortie structurée RouteDecision)
    L-->>G: {"route": "info"}
    W-->>F: event: route
    G->>L: agent Info + 4 outils
    L-->>G: appel get_opening_hours(service="médiathèque")
    W-->>F: event: tool_call
    G->>G: middleware : arguments validés par le schéma
    G->>O: exécution de l'outil
    O-->>G: horaires lus dans le champ Drupal
    W-->>F: event: tool_result
    G->>L: agent Info avec le résultat
    L-->>G: réponse finale
    G->>G: middlewares : liens et téléphones vérifiés
    W-->>F: event: answer {answer, trace_id}
```

Étape par étape, avec le code concerné :

1. **Le site** (`frontend/src/api/site.ts`) envoie un `POST /api/chat` avec la question et, s'il en a un,
   l'identifiant de conversation gardé dans le `sessionStorage`. `EventSource` ne sait faire que des `GET` :
   le flux est donc lu à la main dans `frontend/src/api/sse.ts`.
2. **L'API** (`server/api/app.py`, fonction `chat`) valide la requête avec le modèle `ChatRequest`
   (`server/api/models.py`) : question de 1 à 1000 caractères, identifiant de conversation au format uuid4
   hexadécimal. Le mode éditorial exige le jeton interne. Ensuite viennent la limite de débit par adresse IP (`RateLimiter`, fenêtre glissante d'une minute) et
   un créneau parmi `CHAT_CONCURRENCY` (deux par défaut) : un LLM local sur une carte graphique ne sert pas dix
   requêtes à la fois.
3. **`chat_stream.stream_turn`** démarre un thread qui exécute le tour et renvoie un générateur. Le thread pousse
   les événements dans une file ; le générateur les lit et les écrit au format SSE. Toutes les 15 secondes sans
   événement, il envoie un commentaire `: ping` pour que les proxys ne coupent pas la connexion.
4. **`graph.run_turn_traced`** ouvre la trace Langfuse, puis appelle `graph.stream` en mode `updates`, sous-graphes
   compris : chaque étape qui se termine, y compris à l'intérieur d'un agent, renvoie sa mise à jour de l'état. Chaque route, message ou garde-fou est transmis au rappel
   `on_event`, que `chat_stream.step_events` traduit en événements SSE typés.
5. **Le routeur** classe la question en `info`, `demarche` ou `hors_sujet`, en sortie structurée.
6. **L'agent Info** appelle le modèle avec ses quatre outils. Le modèle choisit `get_opening_hours`, un raccourci
   qui lit le champ Drupal `field_horaires` : l'horaire est exact, il ne dépend pas de la qualité de la recherche. Si
   l'usager cite un jour, le modèle le passe dans `day`, et le code vérifie qu'aucune fermeture ne le concerne.
7. **L'étape `tools` de l'agent** : le middleware `ArgumentsRefuses` valide les arguments avec le schéma Pydantic de
   l'outil, puis l'outil s'exécute et un `ToolMessage` s'ajoute à l'état. La main revient au modèle.
8. **L'agent** répond sans appeler d'outil. Avant de rendre la main, les middlewares vérifient les liens et les
   numéros de téléphone de la réponse.
9. **L'API** rend les liens relatifs (le site React sert les pages sous leur alias) et envoie l'événement `answer`.
   Il contient l'identifiant de trace, qui servira au retour 👍 / 👎 (`POST /api/feedback`, enregistré comme score
   Langfuse).

## 4. Le graphe LangGraph (`server/agents/graph.py`)

### L'état

```python
class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]   # réducteur : les messages s'ajoutent
    mode: Literal["citoyen", "editorial"]
    route: str
    route_secours: bool   # la route vient des règles de secours
```

`messages` utilise le réducteur `add_messages` : un nœud renvoie seulement ses nouveaux messages, LangGraph les
ajoute. Les autres clés sont remplacées à chaque écriture.

### La topologie

```mermaid
flowchart TD
    S((START)) -->|mode éditorial| E
    S -->|mode citoyen| R[routeur]
    R -->|info| AI
    R -->|demarche| AD
    R -->|hors_sujet| H[hors_sujet] --> X((END))
    subgraph AI[agent_info]
        M1[model] <--> T1[tools]
    end
    subgraph AD[agent_demarches]
        M2[model] <--> T2[tools]
    end
    subgraph E[agent_editorial]
        M3[model] <--> T3[tools]
    end
    AI --> X
    AD --> X
    E --> X
```

`build_graph` construit ce graphe. Points à remarquer :

- **Un routeur suivi d'agents spécialisés, pas un agent unique avec tous les outils.** Avec neuf outils, un modèle
  de 12 à 14B se tromperait d'outil bien plus souvent. Chaque agent a un prompt court et trois ou quatre outils.
  `search_site` est partagé par l'agent Info et l'agent Démarches, qui peut vérifier sur le site comment une
  demande est traitée.
- **Chaque agent est un sous-graphe `create_agent`** (LangChain v1) : la boucle « modèle, outils, modèle » est fournie
  par la bibliothèque, et les garde-fous s'y insèrent en middlewares (`server/agents/harness.py`). La première version de la
  démo écrivait cette boucle à la main ; le graphe extérieur (routeur, modes, hors-sujet) reste explicite.
- **Le mode éditorial court-circuite le routeur** : l'arête conditionnelle depuis `START` lit `state["mode"]`.
- **La mémoire** est un `MemorySaver`. L'identifiant de fil vaut `f"{mode}-{thread_id}"` : une conversation
  citoyenne et une conversation éditoriale ne partagent jamais leur historique. `recursion_limit` vaut 20, soit dix
  appels au modèle par agent, ce qui borne une boucle d'outils qui ne finirait pas.
- **La fenêtre de contexte** est gérée par `recent_messages`, appliquée par le middleware `FenetreHistorique` : les 14
  derniers messages, sans commencer par un `ToolMessage` orphelin (un résultat d'outil sans l'appel qui le précède
  ferait rejeter la requête par l'API OpenAI). L'état garde toute la conversation : seul l'appel au modèle est réduit.

### Le routeur

```python
def _router_model():
    schema = RouteDecision.model_json_schema()
    return llm().bind(response_format={"type": "json_schema",
                                       "json_schema": {"name": "route", "strict": True, "schema": schema}})
```

Le schéma JSON de `RouteDecision` est envoyé au serveur de modèles. LM Studio contraint alors la génération par une
grammaire : le modèle ne peut produire que `{"route": "info"}`, `{"route": "demarche"}` ou
`{"route": "hors_sujet"}`. `parse_route` valide quand même la sortie avec Pydantic, en tolérant un texte autour de
l'objet JSON : on ne fait pas confiance à un serveur qui ignorerait `response_format`.

Le routeur ne voit que les six derniers échanges, mis à plat en texte. C'est assez pour comprendre qu'un usager
qui répond « jean@example.com » poursuit une démarche, et peu coûteux en jetons.

Si l'appel échoue ou si la sortie reste inexploitable, `_heuristic_route` choisit la route avec des expressions
régulières (numéro `VLM-…`, « signaler », « lampadaire », présence d'un `@`...) et l'état reçoit
`route_secours=True`. C'est le garde-fou `routage_de_secours`, décrit plus loin.

Pourquoi `bind(response_format=...)` plutôt que `with_structured_output` ? Pour garder la main sur deux points :
le message brut reste disponible pour la validation tolérante, et un échec ne lève pas d'exception au milieu du
graphe. Il devient un repli visible.

### Les agents (`server/agents/harness.py`)

`info_agent`, `demarches_agent` et `editorial_agent` appellent `create_agent` avec un prompt, des outils et une liste
ordonnée de middlewares. Un middleware enveloppe l'appel au modèle (`wrap_model_call`) ou à un outil
(`wrap_tool_call`) : il peut modifier la requête, corriger la réponse, ou rappeler le modèle.

L'ordre de la liste compte : le premier middleware est le plus extérieur. Il voit la requête en premier et la réponse en
dernier.

| Agent | Middlewares, de l'extérieur vers le modèle |
|---|---|
| Info | `FenetreHistorique`, réponse finale, `RechercheDeRepli`, communs |
| Démarches | `FenetreHistorique`, réponse finale, `EmailNonFourni`, communs |
| Éditorial | `FenetreHistorique`, `DonneesNonSourcees`, réponse finale, communs |

- **Réponse finale** : `TelephonesVerifies`, `LiensInconnusRetires`, `LiensRepares`, `BlocsOutilRetires`. La réponse du
  modèle les traverse dans l'autre sens : les faux blocs d'outil sont retirés, les liens réparés, puis les liens encore
  inconnus retirés, et enfin les téléphones vérifiés.
- **Communs** : `DatesDeMois`, `FiltresNonDemandes`, `AppelOutilEcritEnTexte` corrigent les appels d'outils demandés par
  le modèle ; `ArgumentsRefuses` valide leurs arguments juste avant l'exécution.

Presque tous les garde-fous héritent de `_CorrigeReponse` : une méthode `corriger` reçoit la réponse du modèle et rend
la réponse corrigée. La classe de base compare l'avant et l'après, et enregistre chaque correction dans Langfuse. Seuls
`RechercheDeRepli` et `EmailNonFourni` sont plus longs, parce qu'ils rappellent le modèle.

Les messages ajoutés par le harness (recherche de repli, refus d'une adresse) entrent dans l'état, donc dans la mémoire
et dans la trace.

### Les prompts

Ils sont courts et en français, et ils posent la date du jour (`TODAY_FR`) : sans elle, « ce week-end » ou « les
actualités récentes » n'ont pas de sens pour le modèle. Le prompt Info fixe les règles de choix d'outil et de
réponse : répondre directement, appliquer la valeur donnée par l'usager (son quotient familial par exemple), en
cas de contradiction préférer le contenu le plus récent et le signaler, ne citer que des URL lues dans les
résultats. L'essentiel du guidage reste toutefois dans les descriptions d'outils.

### L'exécution d'un tour

`run_turn_traced` est le seul point d'entrée, partagé par l'API et la ligne de commande :

```python
with tracing.trace_turn(question, mode, thread_id) as trace:
    cfg = {"configurable": {"thread_id": f"{mode}-{thread_id}"}, "recursion_limit": 20}
    if trace.callbacks:
        cfg["callbacks"] = trace.callbacks          # callback Langfuse
    for namespace, update in graph.stream({"messages": [HumanMessage(question)], "mode": mode}, cfg,
                                          stream_mode="updates", subgraphs=True):
        ...   # route -> on_event ; garde-fous -> trace ; messages -> on_event ; dernière réponse
```

`subgraphs=True` donne les étapes internes de chaque agent. `_step_name` leur rend un nom lisible pour le site et le
terminal : `model` devient `agent_info` et `tools` devient `outils_info`. Dans Langfuse, elles gardent leur nom
d'origine, rangées sous l'agent.

`run_turn_traced` renvoie un `TurnResult(answer, trace_id)` immuable. Le rappel `on_event(node, item)` reçoit trois types
d'éléments : une chaîne (la route), un `GuardrailNotice` (garde-fou déclenché hors d'un message, celui du
routeur), ou un message LangChain. Chaque interface les affiche à sa façon : `chat_stream.step_events` en SSE,
`cli.trace` dans le terminal.

## 5. Les outils (`server/tools/`)

`catalog.py` donne la liste des outils de chaque agent. Les outils sont rangés par thème : `search.py`, `practical.py`
(agenda, horaires), `crm.py` et `editorial.py`.

| Agent | Outils |
|---|---|
| Info | `search_site`, `get_opening_hours`, `get_agenda`, `query_content` |
| Démarches | `search_site`, `create_request`, `get_request_status` |
| Éditorial | `list_stale_content`, `compare_sources`, `audit_page`, `query_content` |

Chaque outil est déclaré avec `@tool(args_schema=...)`. Le modèle reçoit la docstring comme description et le
schéma Pydantic comme paramètres (valeurs permises, formats, descriptions de champs).

### Les familles d'outils

- **Recherche dans le texte : `search_site`.** L'outil principal. Recherche sémantique avec des filtres optionnels
  sur les métadonnées Drupal (type de contenu, service, date de mise à jour). Si les filtres ne donnent rien,
  l'outil relance sans filtre et le dit au modèle : `(Aucun résultat avec ces filtres : résultats sans filtre.)`.
  Un petit modèle met souvent un filtre trop strict (un libellé de service inexact) ; plutôt que de laisser
  l'agent conclure « rien trouvé », l'outil se corrige lui-même et reste transparent. Chaque extrait est préfixé
  de son type, de sa date de mise à jour et de son URL : le modèle peut trancher entre deux sources et citer la
  bonne.
- **Inventaire : `query_content`.** L'équivalent d'une vue Drupal ou d'un filtre JSON:API : contenus d'un service,
  d'une étiquette, d'une période, avec les champs à renvoyer au choix. Il ne lit pas le texte, et sa description
  le dit en majuscules (« Ne lit PAS le texte des contenus »). Quand le résultat est vide, l'outil liste les
  services existants et renvoie vers `search_site`. Les résultats sont plafonnés à 30 lignes, pour ne pas saturer
  le contexte.
- **Raccourcis métier : `get_opening_hours`, `get_agenda`.** Gardés exprès pour les questions les plus fréquentes,
  avec des données structurées exactes : le champ horaires, les dates de début et de fin des événements. Ce sont
  des exceptions assumées à la règle « un outil par source de données ». `get_opening_hours` tient aussi compte des
  fermetures exceptionnelles, voir [plus bas](#les-fermetures-exceptionnelles).
- **Actions : `create_request`, `get_request_status`.** Elles ont des effets et des règles. `create_request`
  écrit sous verrou (`_crm_lock`, plusieurs tours tournent en parallèle dans l'API) et de façon atomique :
  écriture dans un fichier `.tmp` puis `os.replace`, pour qu'un fichier à moitié écrit ne soit jamais relu. Le
  numéro de suivi et le délai cible (24 heures si la description évoque un danger, sinon 15 jours) sont calculés
  par le code, pas par le modèle.
- **Contrôles déterministes : `list_stale_content`, `compare_sources`, `audit_page`.** Le copilote éditorial ne
  calcule rien lui-même. L'ancienneté d'une page, les années citées dépassées, les phrases de plus de 25 mots,
  la meta description absente ou trop longue sont des calculs Python. `compare_sources` rassemble ce que le site
  dit d'un sujet, regroupé par contenu et trié du plus récent au plus ancien : le modèle n'a plus qu'à lire et
  rédiger, ce qu'il fait bien.

### Les fermetures exceptionnelles

Une fermeture est annoncée par une actualité, alors que le champ horaires de la page garde les horaires habituels.
Constaté en réel avec Gemma 4 : « la piscine est ouverte demain, de 10h à 19h. Cependant, elle est fermée », puis
« elle ne sera donc pas ouverte le 6 janvier », deux jours après la réouverture. Le code fait donc la comparaison :

1. `closures` cherche les actualités plus récentes que la page, qui partagent une étiquette avec elle, dont le titre
   annonce une fermeture et qui ne sont pas terminées ;
2. `closure_period` lit la période (« du 21 décembre 2026 au 4 janvier 2027 ») avec `fr_dates.cited_periods` ;
3. si l'usager cite un jour, le modèle le passe dans l'argument facultatif `day` : l'outil répond « FERMÉ le… », ou
   donne les horaires habituels en précisant qu'aucune fermeture ne concerne ce jour ;
4. sans jour, la fermeture est donnée en premier, puis les horaires habituels avec les dates où ils s'appliquent.

L'ajout est signalé par le garde-fou `actualite_plus_recente`. Limite : une fermeture écrite autrement (« fermée
samedi ») est transmise telle quelle au modèle, sans comparaison de dates.

### Le cache des contenus

`all_nodes()` (`server/knowledge/nodes.py`) est un `lru_cache` sur la liste des contenus Drupal. `refresh()` vide ce cache et reconstruit l'index ;
c'est ce qu'appelle `POST /api/reindex` après une modification dans le back-office. Les raisons de ce choix sont dans
[Pourquoi un cache devant Drupal ?](#pourquoi-un-cache-devant-drupal-).

### Ce que les résultats disent au modèle

Les résultats vides sont des phrases complètes qui expliquent la cause et orientent :

> Aucun événement trouvé dans l'agenda pour ces critères (l'agenda ne contient que les événements à venir ou en
> cours). Pour une information hors agenda, utilisez search_site.

C'est la règle 2 appliquée : un résultat vide est l'endroit où un petit modèle se perd le plus souvent. Plutôt que
d'abandonner ou d'inventer, il suit la piste proposée.

## 6. Les contrats Pydantic

Chaque échange qui traverse une frontière a un modèle Pydantic, défini une seule fois.

### Arguments des outils (`server/tools/schemas.py`)

```python
class CreateRequestArgs(BaseModel):
    """Création d'une demande dans le CRM."""
    category: CategoryArg = Field(description="Catégorie de la demande.")      # Literal de 7 valeurs
    description: Text = Field(min_length=5, ...)
    citizen_name: Text = Field(min_length=2, ...)
    citizen_email: EmailArg = Field(description="Adresse e-mail de l'usager.")
```

Le fichier ne contient que des classes : chacune se lit comme le contrat entre le LLM et un outil. Les formats et la
normalisation sont rangés dans des types nommés (`DateArg`, `EmailArg`, `CategoryArg`...) dans `server/tools/types.py`,
et le message d'erreur renvoyé au modèle est construit dans `server/tools/errors.py`.

Trois effets :

1. **Le modèle voit les contraintes avant d'appeler.** Un `Literal` devient un `enum` dans le schéma de l'outil :
   le modèle choisit parmi `voirie`, `proprete`, `encombrants`... au lieu d'inventer « trottoir ».
2. **Les variantes courantes sont acceptées.** Des validateurs `BeforeValidator` normalisent avant la vérification
   stricte : « État civil » devient `etat_civil`, « Actualités » devient `article`, un numéro de demande en
   minuscules passe en majuscules. On évite ainsi un aller-retour inutile avec le modèle.
3. **Un argument invalide est refusé avant l'exécution,** avec un message que le modèle peut exploiter. Le
   middleware `ArgumentsRefuses` valide les arguments, et `tool_argument_error` écrit le message :

   ```text
   Arguments refusés pour l'outil create_request :
   - category : valeur non autorisée, choisir parmi 'voirie', 'proprete', ..., 'urbanisme' ou 'autre'
   - citizen_email : format attendu, une adresse e-mail valide (demandez-la à l'usager)
   Corrigez les arguments et rappelez l'outil.
   ```

   Le message part en `ToolMessage` avec `status="error"`. En réel, Qwen2.5 corrige son appel au tour suivant.
   Seules les erreurs d'arguments sont traitées ainsi : une vraie panne dans un outil remonte normalement et n'est pas
   présentée au modèle comme une erreur de sa part. Le refus est enregistré dans Langfuse (`arguments_refuses`).

`get_agenda` garde une conversion de date avec `try/except` en plus du schéma : l'expression régulière accepte
`2026-13-45`, que seul `strptime` refuse.

### Formats d'échange (`server/core/schemas.py`)

- **`RouteDecision`** : `route: Literal["info", "demarche", "hors_sujet"]`, avec `extra="forbid"`
  (`additionalProperties: false`, exigé par les schémas stricts de l'API OpenAI).
- **`Demande`** : une demande du CRM. Le fichier est validé à chaque lecture (`TypeAdapter(list[Demande])`) et à
  chaque écriture. Un fichier abîmé lève `CrmFileError` au lieu d'être écrasé par une liste partielle.
- **Événements SSE** : `StartEvent`, `RouteEvent`, `ToolCallEvent`, `ToolResultEvent`, `GuardrailEvent`,
  `AnswerEvent`, `ErrorEvent`, réunis dans `SSE_EVENTS`. `chat_stream.sse()` refuse d'envoyer un événement dont
  le modèle ne correspond pas à son nom.

### Requêtes et réponses de l'API (`server/api/models.py`)

`ChatRequest`, `FeedbackRequest`, `Page`, `DetailOut`, `EventPage`... : ce que l'API accepte et renvoie. `server/api/app.py` ne
contient que les routes, la sécurité et les limites de débit.

Trois fichiers de schémas, donc, un par frontière :

| Fichier | Contrat entre |
|---|---|
| `server/api/models.py` | l'API et ses clients (site React, module Drupal) |
| `server/tools/schemas.py` | le modèle et les outils |
| `server/core/schemas.py` | le routeur, le CRM et les événements du chat |

### Du modèle Pydantic au type TypeScript

```mermaid
flowchart LR
    P[Modèles Pydantic<br/>api/models.py, core/schemas.py] --> O[app.openapi<br/>+ événements SSE]
    O --> J[frontend/openapi.json]
    O --> T[scripts/openapi_ts.py]
    T --> S[frontend/src/api/schema.gen.ts]
    S --> TY[types.ts<br/>noms lisibles]
    TY --> TSC[tsc : signale ce qui casse]
```

Un flux SSE n'a pas de `response_model` : `api.openapi_schema` ajoute donc les modèles des événements au document
OpenAPI. `scripts/export_openapi.py` écrit `frontend/openapi.json` et `frontend/src/api/schema.gen.ts`. Le
générateur TypeScript est écrit en Python (`scripts/openapi_ts.py`, environ cent lignes) parce que
`openapi-typescript` dépend de l'API JavaScript du compilateur, que TypeScript 7 n'expose plus. Il ne couvre que
les constructions utilisées par l'API et lève une erreur explicite sur toute autre, plutôt que de produire un type
faux. Un test échoue tant que les fichiers générés ne sont pas à jour.

## 7. Le harness : garde-fous déterministes

Le modèle se trompe de façon prévisible. Chaque erreur observée en réel a reçu un garde-fou en code, testé, et
visible dans la trace (événement SSE `guardrail`, ligne de commande, tag et niveau `WARNING` dans Langfuse ;
`actualite_plus_recente`, simple complément de recherche, n'a que le tag).

Le code sépare trois questions :

| Fichier | Question |
|---|---|
| `server/agents/guardrails.py` ; dans `server/tools/`, `site_checks.py` (liens et téléphones), `related_news.py` et `practical.py` (actualités plus récentes, fermetures) | **Quoi** vérifier et comment corriger : des fonctions sans dépendance au graphe |
| `server/agents/harness.py` | **Quand** : les middlewares et leur ordre, agent par agent |
| `server/core/tracing.py` (`record_guardrail`) | **Trace** : ce que le modèle avait produit, ce que le harness en a fait |

| Garde-fou | Agent | Erreur du modèle | Réaction du harness |
|---|---|---|---|
| `routage_de_secours` | routeur | Sortie structurée absente ou invalide, serveur indisponible | Route choisie par des règles |
| `recherche_de_repli` | Info | Répond sans avoir lu le texte du site | Lance `search_site` avec la question, puis rend la main |
| `liens_retires` | tous | Invente ou abîme une URL, y compris entre parenthèses simples | Le lien est retiré, son libellé reste |
| `email_non_fourni` | Démarches | Invente ou complète une adresse e-mail | Appel refusé, l'adresse est redemandée |
| `filtre_non_demande` | Info, Démarches, Éditorial | Ajoute à `search_site` un filtre que l'usager n'a pas demandé, ou choisit lui-même le seuil d'ancienneté de `list_stale_content` (6 mois au lieu de la politique du site) | Le filtre ou le seuil est retiré avant l'appel ; l'outil applique `STALE_MONTHS` (12 mois) et l'annonce |
| `appel_outil_repare` | tous | Écrit l'appel d'outil dans le texte de sa réponse (marqueur `<tool_call>` abîmé par la quantification), que le serveur ne reconnaît pas | L'appel est converti en vrai appel et exécuté |
| `donnee_non_sourcee` | Éditorial | Écrit dans sa proposition une date qu'aucune source du tour ne contient (années décalées sur une page à mettre à jour) | Avertissement ajouté à la réponse, texte proposé inchangé |
| `telephone_corrige` | tous | Cite un numéro de téléphone tronqué ou absent du site | Numéro tronqué : complété s'il ne peut correspondre qu'à un seul numéro du site, remplacé par l'accueil de la mairie s'il peut en désigner plusieurs. Numéro inconnu : retiré |
| `date_corrigee` | tous | Filtre « depuis octobre » sur une mauvaise année (`updated_after`) | Date recalculée : le plus récent mois d'octobre passé |
| `bloc_outil_retire` | tous | Ajoute à sa réponse un faux bloc `<tool_response>` (données inventées présentées comme un résultat d'outil) | Bloc retiré de la réponse |
| `lien_repare` | tous | Abîme l'adresse d'un lien réel dans une longue liste (« localhost:801 » au lieu de « localhost:8081 ») | Lien remplacé par la page du site qui a le même chemin, s'il n'y en a qu'une ; sinon retiré par `liens_retires` |
| `actualite_plus_recente` | outils `search_site` et `get_opening_hours` | (classement) Une page ancienne passe devant l'actualité qui la corrige, ou ses horaires ignorent une fermeture exceptionnelle | L'actualité liée par la taxonomie est ajoutée au résultat |

Un appel refusé par son schéma apparaît aussi dans Langfuse, sous le nom `arguments_refuses`, mais sans tag : le modèle se
corrige lui-même au tour suivant.

### Comprendre les middlewares, pas à pas

**L'idée.** Un middleware est un morceau de code placé entre l'agent et ce qu'il appelle : le modèle ou un outil. On peut le
comparer à un relecteur placé entre un rédacteur et l'imprimeur : il voit passer chaque texte, et peut le laisser tel
quel, le corriger, ou le renvoyer au rédacteur. Le rédacteur et l'imprimeur, eux, ne changent pas de méthode.

**Le problème résolu.** `create_agent` écrit la boucle à notre place : appeler le modèle, exécuter les outils demandés,
recommencer jusqu'à la réponse. Mais on veut agir au milieu de cette boucle, par exemple retirer un lien inventé. Les
middlewares sont les emplacements prévus pour cela, sans réécrire la boucle.

**Où peut-on se brancher ?** LangChain propose six points d'accroche :

```mermaid
flowchart TD
    Q([question]) --> BA[before_agent]
    BA --> BM[before_model]
    BM --> WM["wrap_model_call<br/>autour du modèle"]
    WM --> AM[after_model]
    AM -->|outil demandé| WT["wrap_tool_call<br/>autour de l'outil"]
    WT --> BM
    AM -->|réponse finale| AA[after_agent]
    AA --> R([réponse])
```

| Point d'accroche | Quand | Dans la démo |
|---|---|---|
| `before_agent`, `after_agent` | Une fois par question, au début et à la fin | Non utilisés. Pourraient servir à masquer des données personnelles, ou à vérifier une seule fois la réponse finale |
| `before_model`, `after_model` | Avant et après chaque appel au modèle | Non utilisés : `wrap_model_call` couvre les deux |
| `wrap_model_call` | **Autour** de chaque appel au modèle | 11 middlewares |
| `wrap_tool_call` | **Autour** de chaque appel à un outil | 1 middleware : `ArgumentsRefuses` |

**Le plus petit exemple.** Ce middleware ne corrige rien, il montre seulement où l'on se trouve :

```python
from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware

class Observateur(AgentMiddleware):
    def wrap_model_call(self, request, handler):
        print("avant : le modèle va lire", len(request.messages), "message(s)")
        response = handler(request)          # c'est ici que le modèle est appelé
        print("après : le modèle a répondu")
        return response

agent = create_agent(model, tools, middleware=[Observateur()])
```

Tout tient dans deux paramètres :

- `request` : ce qui va être envoyé au modèle (messages, outils, état de la conversation) ;
- `handler` : la fonction qui appelle réellement le modèle. Le middleware décide de l'appeler une fois, deux fois, ou pas
  du tout. C'est ce qui le rend plus puissant qu'une simple étape « avant » ou « après ».

Les exemples suivants viennent de `server/agents/harness.py`, simplifiés (sans la trace Langfuse).

**Exemple 1 : modifier ce que le modèle reçoit.** On agit avant `handler`. Le modèle ne lit que les derniers messages, mais
la conversation complète reste en mémoire :

```python
class FenetreHistorique(AgentMiddleware):
    def wrap_model_call(self, request, handler):
        return handler(request.override(messages=recent_messages(request.messages)))
```

**Exemple 2 : corriger ce que le modèle répond.** On agit après `handler`. Un lien inventé est retiré avant que quiconque
ne le voie :

```python
class LiensInconnusRetires(AgentMiddleware):
    def wrap_model_call(self, request, handler):
        response = handler(request)
        message = response.result[-1]
        if not message.tool_calls:           # seulement la réponse finale, pas une demande d'outil
            message.content, retires = sanitize_links(message.content)
        return response
```

Dans le vrai code, cette mécanique est écrite une seule fois, dans la classe de base `_CorrigeReponse` : chaque garde-fou
de ce type ne fournit que sa règle.

**Exemple 3 : rappeler le modèle.** On appelle `handler` deux fois. Si le modèle allait répondre sans avoir lu le site, sa
réponse est écartée, le harness lance la recherche, puis le modèle répond avec le résultat sous les yeux :

```python
class RechercheDeRepli(AgentMiddleware):
    def wrap_model_call(self, request, handler):
        response = handler(request)
        if response.result[-1].tool_calls or not needs_fallback_search(request.state["messages"]):
            return response                  # le modèle a fait son travail : rien à corriger
        extra = [...]                        # l'appel à search_site et son résultat
        second = handler(request.override(messages=[*request.messages, *extra]))
        return ModelResponse(result=[*extra, *second.result])
```

**Exemple 4 : empêcher l'exécution d'un outil.** On n'appelle pas `handler`. Si les arguments sont faux, l'outil n'est jamais
exécuté, et le modèle reçoit une explication qui lui permet de se corriger :

```python
class ArgumentsRefuses(AgentMiddleware):
    def wrap_tool_call(self, request, handler):
        call = request.tool_call
        try:
            request.tool.args_schema.model_validate(call["args"])
        except ValidationError as exc:
            explication = ...                # message en français : champ faux, valeur attendue
            return ToolMessage(explication, tool_call_id=call["id"], status="error")
        return handler(request)              # arguments corrects : l'outil est exécuté
```

**Plusieurs middlewares : l'ordre compte.** Ils s'emboîtent comme des poupées russes. Le premier de la liste est le plus
extérieur : il voit la requête en premier et la réponse en dernier.

```text
middleware=[LiensInconnusRetires(), LiensRepares()]

requête  →  LiensInconnusRetires  →  LiensRepares  →  modèle
réponse  ←  LiensInconnusRetires  ←  LiensRepares  ←  modèle
```

Un lien abîmé est donc d'abord réparé, puis les liens encore inconnus sont retirés. Dans l'ordre inverse, un lien réparable
serait supprimé avant d'avoir pu être réparé.

**Pourquoi `wrap_model_call` plutôt que `after_model` ?** Quand `after_model` s'exécute, la réponse est déjà enregistrée dans
l'état de l'agent : il faudrait la remplacer après coup. Avec `wrap_model_call`, elle est corrigée avant d'être enregistrée,
et le modèle peut être rappelé au même endroit.

**Ce qui n'est pas un middleware.** `routage_de_secours` est dans le routeur, qui est un nœud LangGraph et non un agent.
`actualite_plus_recente` est dans les outils, car il complète leur résultat.

### Le cas des tarifs de la cantine : deux garde-fous pour une même erreur

Question : « Combien coûte la cantine avec un quotient familial de 800 euros ? ». La page des tarifs date de 2024 ;
une actualité de décembre 2025 annonce les tarifs 2026 (défaut volontaire n°2). Deux causes distinctes, observées
en réel avec Qwen2.5 14B, menaient à la réponse périmée :

1. **Le modèle filtre de lui-même** : il appelle `search_site(..., content_type="page")`, alors que le prompt et la
   description de l'outil disent « sans filtre en général » et « seulement si l'usager les demande ». L'actualité
   est exclue d'office. `drop_unrequested_filters` compare chaque filtre aux mots de la question (`TYPE_WORDS`,
   noms de service, mots de date) et retire ceux qu'elle ne justifie pas, avant l'exécution. La consigne existait :
   seul le code la fait respecter.
2. **Le classement vectoriel** : même sans filtre, la question complète classe la page (longue, détaillée) devant
   l'actualité (courte), au-delà des 6 premiers résultats. Un seuil sur l'écart de score serait fragile (« Plan
   grand froid » est aussi proche d'une question sur la carte d'identité). Le lien vient donc de la taxonomie
   Drupal : `related_news.newer_news` ajoute, après une page trouvée, les actualités plus récentes qui partagent au moins
   deux étiquettes avec elle (au plus deux actualités). Une seule étiquette commune (« tarifs ») ne suffit pas.
   `search_site` renvoie la liste dans l'artefact de son résultat (`response_format="content_and_artifact"`), ce
   qui rend l'ajout visible dans la trace.

Le prompt fait le reste : « si deux contenus se contredisent, applique le plus récent ». Le harness garantit que le
modèle a les deux sous les yeux. En production, la vraie correction est éditoriale : le copilote signale déjà la
page périmée, et une référence entre contenus (champ « contenu mis à jour par ») rendrait le lien explicite.

### Recherche de repli

`needs_fallback_search` regarde les messages du tour en cours (depuis la dernière question de l'usager). Le
garde-fou se déclenche si aucun `search_site` n'a abouti et que les autres outils n'ont rien trouvé, ou ont été
refusés par leur schéma (`status == "error"`). Le harness fabrique alors un `AIMessage` avec un appel à
`search_site`, marqué `repli_harness`, puis le `ToolMessage` correspondant, et rappelle le modèle avec ces deux
messages (middleware `RechercheDeRepli`). Pour le modèle, c'est comme s'il avait lui-même cherché. Pour la trace, l'appel est attribué au harness.

### Liens et téléphones vérifiés

`repair_links` répare d'abord un lien abîmé dont le chemin désigne une seule page du site. `sanitize_links` compare ensuite chaque URL de la réponse finale à la liste des contenus réels (`known_urls`). Un lien
Markdown inconnu devient son libellé ; une URL nue inconnue est supprimée. Les liens retirés sont rangés dans
`response_metadata["liens_retires"]`. `sanitize_phones` fait de même avec les numéros de téléphone du site.

### E-mail fourni par l'usager

Pydantic vérifie le format d'une adresse, pas sa provenance. Avec une adresse incomplète (« ana.lopez »), Qwen2.5 a
produit `ana.lopez@exemple.com`, bien formée. `invented_emails` vérifie que l'adresse passée à `create_request`
figure dans un message de l'usager, dans toute la conversation et sans tenir compte de la casse. Sinon :

1. l'appel est marqué `email_non_fourni` et le harness répond à chaque appel d'outil par un `ToolMessage` d'erreur
   (`EMAIL_REFUSAL`, ou `NOT_RUN` pour les autres appels du même message, car l'API exige une réponse par appel) ;
2. le modèle est rappelé et doit redemander l'adresse ;
3. s'il invente encore, ou rappelle un outil, le harness remplace sa réponse par une question fixe
   (`EMAIL_QUESTION`).

La demande n'est jamais créée avec une adresse que l'usager n'a pas écrite.

### Routage de secours

Le routeur renvoie `route_secours=True`. `run_turn_traced` l'ajoute aux garde-fous de la trace et émet un
`GuardrailNotice`, car il n'y a pas de message d'agent qui puisse porter l'information.

### Pourquoi ces garde-fous sont dans la boucle de l'agent

- Ils agissent avant que la réponse n'entre dans l'état : la mémoire de la conversation ne contient jamais un
  lien inventé, ni une demande créée avec une fausse adresse.
- Ils produisent des messages : le modèle voit ce que le harness a fait et le prend en compte au tour suivant.
- Ils sont déterministes et testés avec un LLM simulé (`tests/test_guardrail*.py`, `tests/test_harness_middleware.py`,
  `tests/test_offline.py`).
- Ils sont indépendants : on en ajoute, retire ou déplace un en changeant une liste dans `server/agents/harness.py`.

## 8. La recherche : index vectoriel (`server/knowledge/index.py`)

### Découpage

`chunk_node` produit un extrait par section du corps (`html_to_text` ramène tous les titres HTML à `## `), préfixé
du titre de la page. Les sections d'une page
municipale (« Tarifs », « Pièces à fournir », « Horaires ») sont des unités de sens. Un découpage par nombre de
caractères mélangerait deux sujets dans un même extrait. Le préfixe de titre garde le contexte : la section
« Tarifs » de la cantine ne se confond pas avec celle du conservatoire.

Des extraits synthétiques sont ajoutés à partir des champs structurés : horaires, date et lieu d'un événement,
numéro et date de parution du magazine. Ils rendent ces informations trouvables par une question en langage
naturel (« quand a lieu le concert de Noël ? »), même quand le corps du texte ne les répète pas.

#### Pourquoi pas un découpeur de LangChain ?

Le projet n'utilise pas `langchain-text-splitters`. Les rédacteurs ont déjà découpé les pages avec des titres : une
expression régulière suffit pour suivre cette structure. L'équivalent le plus proche serait
`MarkdownHeaderTextSplitter` ou `HTMLHeaderTextSplitter`, qui ne produiraient pas les extraits synthétiques.

Sur les données de la démo, 63 contenus donnent 113 extraits, de 203 caractères en médiane et 578 au maximum. Avec un
`RecursiveCharacterTextSplitter` réglé à 1 000 caractères, aucun corps de page ne serait coupé (le plus long fait
707 caractères) : on aurait un extrait par page, donc une recherche moins précise.

Limite connue : rien ne borne la taille d'une section. Avec de vrais contenus, on ajouterait un découpage récursif sur
les seules sections trop longues.

#### Les techniques de LangChain et quand les utiliser

| Famille | Classes | Quand les utiliser |
|---|---|---|
| Séparateur unique | `CharacterTextSplitter` | Texte très régulier. Un bloc sans séparateur peut dépasser la taille voulue |
| Récursif | `RecursiveCharacterTextSplitter` | Choix par défaut recommandé par LangChain : paragraphe, puis ligne, puis mot |
| Tokens | `TokenTextSplitter`, `SentenceTransformersTokenTextSplitter` | Limite stricte du modèle. Peut couper une phrase |
| Phrases | `NLTKTextSplitter`, `SpacyTextSplitter`, `KonlpyTextSplitter` (coréen) | Textes rédigés, phrases à garder entières |
| Markdown | `MarkdownHeaderTextSplitter`, `MarkdownTextSplitter` | Documentation, wiki. Le premier met les titres en métadonnées |
| HTML | `HTMLHeaderTextSplitter`, `HTMLSectionSplitter`, `HTMLSemanticPreservingSplitter` | Pages web, CMS. Le dernier préserve tableaux et listes |
| JSON | `RecursiveJsonSplitter` | Réponses d'API, configurations |
| Code, LaTeX | `RecursiveCharacterTextSplitter.from_language`, `PythonCodeTextSplitter`, `LatexTextSplitter` | Code source, articles scientifiques |
| Sémantique | `SemanticChunker` | Longs textes sans titres (transcriptions, comptes rendus) |

- **Le découpage sémantique** calcule l'embedding des phrases et coupe quand le sujet change. Ici, il coûterait plus
  cher et serait moins prévisible, pour retrouver des frontières que les titres donnent déjà. De plus,
  `SemanticChunker` vient de `langchain-experimental`, un paquet dont l'arrêt est annoncé (vérifié en décembre 2026).
- **Le découpage par sentiment** n'est pas une technique standard, et LangChain n'en propose pas. Le sentiment n'aide
  pas à trouver un tarif. Il serait utile en métadonnée, sur des avis ou des transcriptions d'appels.
- **Deux compléments au découpage** : chercher sur de petits extraits mais donner au modèle la section ou la page
  entière (« parent-document ») ; faire ajouter par un LLM une phrase de contexte à chaque extrait (« contextual
  retrieval »). Le préfixe de titre est une version simple et gratuite du second.

#### Et pour des documents PDF ?

La démo n'indexe aucun PDF. LangChain n'a pas de découpeur spécifique : on extrait d'abord le texte, puis on le découpe
avec une des techniques ci-dessus. La qualité se joue à l'extraction, car un PDF décrit une mise en page : sauf s'il
est balisé, il n'indique ni titres, ni paragraphes, ni tableaux.

| Type de PDF | Extraction | Découpage |
|---|---|---|
| Texte simple, une colonne | `PyPDFLoader`, `PyMuPDFLoader` | `RecursiveCharacterTextSplitter` |
| Titres, colonnes, tableaux | Docling, PyMuPDF4LLM ou Marker, vers Markdown | Par titres, puis récursif sur les sections trop longues |
| Scanné | OCR (Tesseract, Azure Document Intelligence...) ou modèle de vision | Selon la structure retrouvée |
| Schémas, formulaires complexes | Modèle de vision, page par page | Un extrait par page |

Certains outils d'extraction ont leur propre découpage, qui s'appuie sur la structure retrouvée : `HybridChunker` chez
Docling, `chunk_by_title` chez Unstructured.

Points d'attention : une page n'est pas une unité de sens (une phrase peut continuer sur la suivante) ; un tableau
reste entier, ou son en-tête est répété dans chaque extrait ; les en-têtes et pieds de page sont retirés avant le
découpage ; le numéro de page est gardé en métadonnée pour citer la source.

Pour indexer par exemple les délibérations du conseil municipal, Docling serait un bon candidat : il tourne en local, et
son export Markdown se rapproche du format que `chunk_node` découpe déjà. Il faudrait ajouter une taille maximale par
section et le numéro de page.

### Métadonnées et filtres

Chaque extrait porte `nid`, `title`, `url`, `bundle`, `service` (normalisé sans accents) et `changed` (une
vraie colonne `date`). Les filtres de `search_site` deviennent une clause `WHERE` paramétrée, construite par
`vector_store.where_clause` : jamais de valeur dans le texte SQL. Le filtre par service garde les contenus sans
service (actualités, FAQ), souvent les plus récents et les plus pertinents.

### Le stockage : PostgreSQL et pgvector (`server/knowledge/vector_store.py`)

Une table `extraits`, une ligne par extrait, avec une colonne `embedding` de type `vector(1024)`. La recherche est
une requête SQL ordinaire :

```sql
SELECT texte, nid, title, url, bundle, service, changed, 1 - (embedding <=> %s::vector) AS score
FROM extraits WHERE bundle = %s AND changed >= %s
ORDER BY embedding <=> %s::vector LIMIT 6
```

`<=>` est la distance cosinus de pgvector. Choix à connaître :

- **Recherche exacte, sans index HNSW.** À 113 extraits, parcourir toute la table prend moins d'une milliseconde et
  donne le résultat exact. Un index approché peut perdre des résultats quand on filtre. Au-delà de quelques
  dizaines de milliers d'extraits, on ajouterait `CREATE INDEX ... USING hnsw (embedding vector_cosine_ops)`, avec
  `hnsw.iterative_scan` pour garder les filtres justes.
- **Remplacement atomique.** `replace` supprime et recrée la table dans une seule transaction. Le DDL de PostgreSQL
  est transactionnel : une recherche concurrente lit l'ancien index jusqu'au `COMMIT`.
- **Pourquoi PostgreSQL** : une base standard, que les équipes d'exploitation connaissent déjà ; environ 30 Mo de
  mémoire, ce qui compte sur un poste qui fait aussi tourner le LLM ; des filtres en SQL ; et le plein texte natif
  (`tsvector`, racinisation française) pour une future recherche hybride. MongoDB Atlas Local a été envisagé : il
  fait l'hybride nativement, mais son moteur de recherche (`mongot`, en Java) coûte au moins un Go de plus.
- **Sans base** (`VECTOR_DB_URL` vide), `MemoryStore` garde l'index dans le processus, avec la même interface et
  les mêmes filtres. C'est ce qu'utilisent les tests ; un test d'intégration compare les deux implémentations sur
  un vrai PostgreSQL quand `TEST_VECTOR_DB_URL` est renseignée.

### Version de l'index

La table `index_meta` stocke la clé de l'index, `f"{INDEX_VERSION}:{EMBED_MODEL}"`. Si l'index est absent, ou
construit avec un autre modèle d'embeddings ou d'anciennes métadonnées, `search` le reconstruit avant de
répondre. Changer de modèle d'embeddings ne casse donc jamais la recherche (dimensions incompatibles). On
incrémente `INDEX_VERSION` quand les métadonnées indexées changent.

### Embeddings

bge-m3, multilingue et bon en français, servi par LM Studio via `/v1/embeddings`. Dans les tests,
`EMBED_MODEL=fake` active `_FakeEmbeddings` : un hachage de mots, déterministe, sans serveur.

### Exemple complet : la page de la cantine, du HTML à la recherche

La page n°4, « Restauration scolaire et tarifs de la cantine » (`data/jsonapi/node--page.json`), suit toutes les étapes.
Les valeurs ci-dessous ont été obtenues avec le vrai modèle bge-m3.

**1. Le HTML de Drupal** (abrégé) :

```html
<p>Les 5 écoles élémentaires et maternelles de la ville disposent d'un restaurant scolaire. [...]</p>
<h2>Tarifs 2024-2025</h2><p>Le prix du repas dépend du quotient familial : tranche A [...]</p>
<h2>Inscription</h2><p>L'inscription se fait sur le Portail Famille avant le 15 juillet. [...]</p>
```

**2. Le texte** : `html_to_text` transforme les titres en `## ` et retire les autres balises.

```
Les 5 écoles élémentaires et maternelles de la ville disposent d'un restaurant scolaire. [...]
## Tarifs 2024-2025
Le prix du repas dépend du quotient familial : tranche A [...]
## Inscription
L'inscription se fait sur le Portail Famille avant le 15 juillet. [...]
```

**3. Le découpage** : `chunk_node` coupe avant chaque `## ` et place le titre de la page en tête de chaque extrait.

| Extrait | Contenu après le titre de la page | Taille |
|---|---|---|
| `4-0` | Introduction | 219 caractères |
| `4-1` | Tarifs 2024-2025 | 295 caractères |
| `4-2` | Inscription | 277 caractères |

L'identifiant est `nid-position`. Les trois extraits portent les mêmes métadonnées : `bundle=page`, `service=education`,
`changed=2024-08-26` et l'URL de la page.

**4. L'embedding** : chaque extrait devient un vecteur de 1 024 nombres, de longueur 1.

```
4-0 -> [-0.0049, 0.0226,  0.0120, 0.0187, -0.0203,  0.0032, ...]
4-1 -> [-0.0182, 0.0153, -0.0130, 0.0102, -0.0165, -0.0043, ...]
4-2 -> [-0.0030, 0.0248,  0.0097, 0.0373, -0.0389, -0.0410, ...]
```

Un nombre isolé n'a pas de sens : seule compte la proximité entre deux vecteurs.

**5. La recherche** : la question est encodée par le même modèle, puis comparée aux extraits (similarité cosinus).

| Question | `4-0` introduction | `4-1` tarifs | `4-2` inscription |
|---|---|---|---|
| Combien coûte un repas à l'école ? | 0,611 | **0,692** | 0,529 |
| Comment inscrire mon enfant à la cantine ? | 0,534 | 0,523 | **0,684** |

Dans les deux cas, l'extrait en gras est aussi le premier des 113 extraits du site. La même page répond à deux
questions différentes, chaque fois avec le bon passage : c'est l'intérêt du découpage par section. La première question
ne contient ni « tarif » ni « cantine » : la recherche porte sur le sens, pas sur les mots.

**6. La limite** : pour le prix du repas, le premier résultat est la page des tarifs 2024-2025, périmée. L'actualité des
tarifs 2026 n'arrive que deuxième (0,632), car un embedding mesure la ressemblance, pas la fraîcheur. Le garde-fou
`actualite_plus_recente` compense : voir « Le cas des tarifs de la cantine » dans la partie 7.

## 9. La lecture de Drupal (`server/knowledge/drupal_client.py` et `server/knowledge/content.py`)

### Le client JSON:API

`load_nodes` lit les cinq types de contenu (`page`, `article`, `faq`, `evenement`, `publication`) :

- depuis un Drupal si `DRUPAL_BASE_URL` est renseignée : `GET /jsonapi/node/{bundle}?filter[status]=1&include=field_tags`,
  en suivant `links.next` pour la pagination ;
- sinon depuis les fichiers d'export `data/jsonapi/`, au même format (tests et lancement sans Docker).

Détails qui comptent face à un vrai Drupal :

- **Étiquettes** : ce sont des termes de taxonomie. JSON:API renvoie des références dans `relationships` et les
  noms dans `included`. `resolve_tags` les ramène en liste de noms.
- **Types de contenu hétérogènes** : un type sans champ `field_tags` fait échouer `include` (HTTP 400) ; le client
  relit sans `include`. Un type absent (HTTP 404, Drupal installé avant l'ajout du type) est ignoré avec un
  avertissement.
- **Champs absents et champs vides** : `meta_description` vaut `None` si le champ n'existe pas pour ce type de
  contenu, et `""` s'il existe mais est vide. Le copilote ne signale l'absence de meta description que pour les
  types qui en ont une.
- **Le texte** : `html_to_text` convertit les titres HTML en `## ...`, ce qui sert ensuite au découpage par section.

Seuls les contenus publiés sont lus (`filter[status]=1`), avec les droits d'un visiteur anonyme : les agents ne
peuvent pas voir un brouillon.

### Le service de contenus

`server/knowledge/content.py` contient les règles d'affichage du site : rubrique d'un contenu à partir de ses étiquettes,
alertes (actualités récentes étiquetées travaux, coupure, fermeture), démarches, agenda à venir, dernier numéro du
magazine. Les fonctions sont pures (contenus et date en paramètres) et testées. Elles sont partagées par l'API
et par l'outil `get_agenda` : le site et l'agent ont la même définition de « à venir ».

`NodeStore` garde les contenus en mémoire 60 secondes. Un seul thread rafraîchit à la fois, les autres servent le
cache. Si Drupal est injoignable, la dernière version connue est servie et une nouvelle tentative a lieu après
15 secondes.

### Pourquoi un cache devant Drupal ?

Le cache ne compense pas une lenteur de Drupal, mais la façon dont le code le lit. `load_nodes()` relit tout le site à
chaque appel (au moins une requête HTTP par type de contenu, donc cinq), puis le filtrage se fait en Python. Sans
cache, afficher une seule actualité rechargerait les 63 contenus, et un agent qui enchaîne trois outils pourrait
relire le site trois fois. À l'échelle de la démo, ce ne serait pas bloquant : le cache est un choix de conception,
pas une nécessité de performance.

Il y a deux caches, avec deux rôles :

| | Site React (`NodeStore`, `server/knowledge/content.py`) | Agents (`all_nodes()`, `server/knowledge/nodes.py`) |
|---|---|---|
| Durée | 60 secondes | Jusqu'à `./run.sh reindex` |
| But principal | Éviter les relectures, tenir si Drupal tombe | Rester cohérent avec l'index vectoriel |

Côté agents, l'index vectoriel est déjà une copie de Drupal, figée à la dernière indexation. Si `query_content` lisait
Drupal en direct, il pourrait lister une page que `search_site` ne trouve pas encore.

**La contrepartie.** Après une modification dans Drupal, le site est à jour en une minute environ, mais les agents
gardent l'ancienne version jusqu'à la réindexation. À garder en tête pendant la démo.

**L'accès direct est possible,** en ne demandant que le nécessaire avec les filtres JSON:API :

```
/jsonapi/node/article?filter[status]=1&sort=-changed&page[limit]=5
```

Drupal a aussi ses propres caches, invalidés quand un contenu change. Mais il faudrait traduire les règles de
`content.py` en requêtes et renoncer à la tolérance aux pannes, et la recherche sémantique aurait toujours besoin de
son index. Sur un site de plusieurs milliers de pages, tout charger en mémoire ne serait plus adapté : on passerait à
ces requêtes ciblées, et Drupal préviendrait l'API à chaque publication (webhook) pour ne réindexer que le contenu
modifié.

## 10. L'API et le flux SSE (`server/api/app.py` et `server/api/chat_stream.py`)

### Les routes

| Route | Accès | Rôle |
|---|---|---|
| `GET /api/articles`, `/alerts`, `/events`, `/publications`, `/demarches`, `/content` | public | Contenus du site React |
| `POST /api/chat` | public (citoyen), jeton (éditorial) | Un tour de conversation, en SSE |
| `POST /api/feedback` | public | Retour 👍 / 👎, score Langfuse |
| `GET /api/health` | public | État, et si Langfuse est actif |
| `POST /api/reindex` | jeton | Relit Drupal et reconstruit l'index |
| `GET /api/requests` | jeton | Demandes du CRM (données personnelles) |

Le site React ne parle qu'à cette API, jamais directement à Drupal. Le jeton interne (`API_ADMIN_TOKEN`, comparé à
temps constant avec `hmac.compare_digest`) désactive les routes internes s'il est absent.

### Le flux SSE

Les événements, dans l'ordre d'un tour : `start`, puis `route`, `tool_call`, `tool_result` et `guardrail` au fil
des étapes, puis `answer` ou `error`.

Décisions de conception :

- **Un thread par tour, lancé avant le premier `yield`.** Le créneau LLM est libéré dans le `finally` du thread,
  quand le graphe a fini, même si le client s'est déconnecté. Si le thread démarrait dans le générateur, un client
  parti avant de lire le flux laisserait le créneau bloqué pour toujours.
- **Le contenu des outils n'est diffusé qu'à la console interne** (`with_results=internal`). Pour le site public,
  `ToolResultEvent` n'a pas de champ `content` (`exclude_unset=True`) : le résultat de `get_request_status` ne
  doit pas circuler vers n'importe quel navigateur.
- **Le lien Langfuse** n'est exposé qu'à la console interne. Le site public reçoit l'identifiant de trace, qui
  sert seulement au retour 👍 / 👎.
- **Les erreurs** donnent un message générique à l'usager. Le détail (serveur de modèles arrêté, modèle absent)
  reste dans les journaux du serveur.

## 11. La traçabilité avec Langfuse (`server/core/tracing.py`)

Un tour égale une trace :

| Attribut Langfuse | Valeur |
|---|---|
| session | identifiant de conversation |
| user | mode (citoyen ou éditorial) |
| tags | mode, route choisie, `garde-fou:<nom>` pour chaque garde-fou déclenché |
| metadata | route et garde-fous |
| niveau | `WARNING` si un garde-fou s'est déclenché (sauf `actualite_plus_recente` seul), `ERROR` si le tour a échoué |
| enfants | étapes LangGraph, appels au LLM (prompt, outils proposés, réponse, jetons), outils, et une observation `guardrail` par garde-fou déclenché |
| score | `retour-usager`, booléen, depuis le bouton 👍 / 👎 |

Les enfants viennent du `CallbackHandler` LangChain de Langfuse, passé dans la configuration de `graph.stream`.
L'observation racine est ouverte par `trace_turn`, un gestionnaire de contexte qui garantit deux propriétés :

- **sans clés Langfuse, rien ne change** : `trace_turn` renvoie un `TurnTrace` vide ;
- **Langfuse n'est jamais un point de panne** : chaque appel au SDK est protégé. Les contextes sont empilés dans un
  `ExitStack` fermé « silencieusement », pour qu'une erreur de Langfuse à la fermeture ne masque pas la réponse.

Chaque garde-fou déclenché devient une observation `guardrail` (`record_guardrail`), rangée sous l'étape où il agit :
en entrée ce que le modèle avait produit, en sortie ce que le harness en a fait. On voit donc la correction, pas
seulement son nom.

Le retour 👍 / 👎 utilise un identifiant de score déterministe (`{trace_id}-retour-usager`) : un usager qui change
d'avis remplace son retour au lieu d'en ajouter un.

L'évaluation (`scripts/evaluer.py`) utilise les mêmes traces : chaque conversation de référence est jouée dans une
expérience Langfuse, et ses scores sont posés sur la trace. Voir [la stratégie de test](#14-la-stratégie-de-test).

Le serveur Langfuse (version figée, base Postgres, ClickHouse, Redis, MinIO) fait partie du compose de la démo
(`docker/langfuse/compose.yml`). Le projet, le compte et les clés sont créés au démarrage à partir des variables
`LANGFUSE_INIT_*`, générées localement par `scripts/init_env.py`.

## 12. Le site React (`frontend/`)

React, Vite et TypeScript. Le site reproduit un site municipal (accueil, actualités, agenda, démarches, pages de
contenu) et contient l'assistant dans un panneau latéral.

- `src/api/sse.ts` : lecture d'un flux SSE renvoyé par un `POST`. Découpe les blocs sur une ligne vide, ignore les
  commentaires (`: ping`) et les données illisibles, gère les fins de ligne `\r\n`.
- `src/api/site.ts` : appels à l'API ; `askAssistant` transforme le flux en étapes typées (`ChatStep`) et en
  réponse finale.
- `src/components/assistant/AssistantContext.tsx` : état de la conversation. Pendant la réponse, `statusFor`
  traduit l'étape en cours en langage usager (« Consultation de l'agenda… ») ; les noms d'outils restent dans la
  trace technique. L'identifiant de conversation est gardé dans le `sessionStorage`.
- `src/api/schema.gen.ts`, `src/api/types.ts` : types générés depuis l'API, et leurs noms lisibles.

En Docker, le site est construit puis servi par nginx (port 8082), qui transmet `/api` à l'API. En développement,
Vite fait de même sur le port 5173.

## 13. L'infrastructure Docker

| Service | Rôle |
|---|---|
| `db` | MariaDB de Drupal |
| `drupal` | Drupal 11, installé et rempli au premier démarrage |
| `vectordb` | PostgreSQL + pgvector : index vectoriel des agents (~30 Mo de mémoire) |
| `api` | API FastAPI et agents ; indexe Drupal au démarrage |
| `front` | Site React servi par nginx |
| `langfuse-*` | Serveur Langfuse et ses dépendances |

Le LLM ne tourne pas dans Docker : sur Mac, un conteneur n'a pas accès au GPU Apple et serait 5 à 10 fois plus
lent. L'API joint LM Studio sur l'hôte via `host.docker.internal`.

L'installation de Drupal est automatique et reprenable (`docker/drupal/entrypoint.sh`) : `drush site:install`,
puis `setup.php` (types de contenu et champs, idempotent), puis `import.php` (contenus de `data/jsonapi/`). Un
fichier témoin versionné (`.demo-ready-v2`) indique que la configuration est faite. Changer sa version rejoue les
scripts idempotents sur un Drupal déjà installé, ce qui a servi à ajouter les types `evenement` et `publication`.

### Le module Drupal `valmont_copilote`

`docker/drupal/modules/valmont_copilote` est copié dans l'image et activé à chaque démarrage. Il n'écrit jamais dans
les contenus. Utilisation et configuration : [README du module](../docker/drupal/modules/valmont_copilote/README.md).

| Fichier | Rôle |
|---|---|
| `src/CopiloteClient.php` | Appelle l'API avec le jeton interne, en imposant le mode éditorial |
| `src/Controller/CopiloteController.php` | Tableau de bord, audit d'une page, relais du flux SSE |
| `src/ContentReview.php` | Contenus à revoir, avec les règles de `list_stale_content`, sans LLM |
| `src/Hook/CopiloteHooks.php` | Bouton « Auditer cette page » du formulaire d'édition |
| `js/format.js`, `js/panel.js` | Lecture du SSE et du Markdown (jamais convertis en HTML), affichage |

Le navigateur ne parle qu'à Drupal, qui vérifie la permission et le jeton CSRF avant de relayer. L'audit ne transmet
que l'identifiant du contenu : c'est Drupal qui écrit la question, après avoir vérifié l'accès.

Au démarrage, l'API attend que Drupal réponde (`python -m server.knowledge.index --wait 900`), construit l'index, puis lance
uvicorn.

## 14. La stratégie de test

`EMBED_MODEL=fake python -m pytest tests -q` (ou `./run.sh test`) : près de 300 tests, en quelques secondes, sans LLM, sans Docker,
sans réseau.

| Fichier | Ce qu'il vérifie |
|---|---|
| `test_offline.py` | Données, recherche, outils, lecture JSON:API (transport HTTP simulé), graphe de bout en bout avec un LLM scripté |
| `test_schemas.py` | Routeur en sortie structurée et repli, schémas des outils, message d'erreur, autocorrection du modèle, CRM |
| `test_harness_middleware.py` | Agents `create_agent` : arguments refusés expliqués au modèle, étapes d'un tour |
| `test_guardrail_email.py`, `test_guardrail_filtre.py`, `test_guardrail_seuil.py`, `test_guardrail_dates.py`, `test_guardrail_actualite.py`, `test_guardrail_appel_outil.py` | Un fichier par garde-fou, à partir d'erreurs constatées |
| `test_guardrails_comparatif.py` | Garde-fous ajoutés après le comparatif des modèles : téléphones, liens réparés, dates de mois, blocs d'outil |
| `test_horaires_fermeture.py` | Fermetures exceptionnelles, jour demandé, périodes citées |
| `test_compare_sources.py`, `test_fr_dates_effet.py` | Contradictions entre contenus, dates d'effet d'un changement |
| `test_vector_store.py`, `test_index_demarrage.py`, `test_carte_index.py` | Stockage des extraits, indexation au démarrage, carte de l'index |
| `test_api.py` | Routes, SSE, sécurité (jeton, limites, validation), libération du créneau LLM |
| `test_content.py` | Règles d'affichage du site |
| `test_tracing.py` | Langfuse désactivé, en panne, attributs de trace, observations des garde-fous, score |
| `test_openapi_export.py` | Fichiers générés à jour, générateur TypeScript |
| `test_evaluation.py` | Calcul des scores de l'évaluation, cohérence du jeu de questions avec le site |
| `test_architecture.py` | Règle des couches : `api`, `agents`, `tools`, `knowledge`, `core` |
| `test_evaluation_recherche.py` | Métriques de la recherche et cohérence du jeu annoté |
| `test_init_env.py` | Création de `.env` et de ses secrets locaux |

Le LLM est simulé par de petites classes qui implémentent `bind`, `bind_tools` et `invoke` : `ScriptedLLM` (une
route, un appel d'outil, une réponse), `GivesUpLLM` (répond sans outil, pour tester la recherche de repli),
`SelfCorrectingLLM` (se trompe d'arguments puis corrige), `EmailLLM`. On teste ainsi le comportement du harness
face à une erreur précise du modèle, ce qu'un vrai modèle ne permet pas de reproduire à coup sûr.

### L'évaluation avec le vrai modèle

Les tests ne disent rien de la qualité des réponses d'un vrai modèle. `./run.sh eval` (`scripts/evaluer.py`) la mesure :
21 conversations de référence (`evals/questions.json`), jouées dans des conditions fixes, et notées par du code sur la
route, les faits, les sources, les outils et les textes interdits. Les scores vont dans Langfuse, où l'on compare deux
exécutions. Mode d'emploi :
[README](../README.md#évaluer-les-agents-avec-le-vrai-modèle).

Deux enseignements :

- une évaluation peut être trop indulgente : elle acceptait « ouverte demain […] cependant fermée », car elle cherchait
  seulement « fermée ». D'où le critère `interdits`, qui refuse la contradiction ;
- un essai réel reste utile : c'est lui qui a montré ce défaut, à une autre date que celle de l'évaluation.

### L'évaluation de la recherche seule

`./run.sh eval-recherche` (`scripts/evaluer_recherche.py`) note l'étage du dessous : 20 requêtes annotées
(`evals/recherche.json`), sans modèle de chat, avec Recall, MRR et NDCG sur les 6 extraits de `search_site`. Le score
`sources` de l'évaluation précédente dit quelles pages sont citées, pas lesquelles ont été trouvées. Ces métriques ne se
déduisent pas des traces Langfuse : une trace contient les pages trouvées, jamais celles qui ont été manquées. Mode
d'emploi et résultats : [README](../README.md#évaluer-la-recherche-seule).

### Les autres tests

Module Drupal : `node --test docker/drupal/tests/*.mjs` (flux SSE, Markdown, liens dangereux).

Côté site : `npx tsc -b` et `npx vitest run` (lecture du SSE, appels à l'API, libellés d'état).

## 15. Comparaison avec une architecture base de données et SQL

« Classique » peut désigner deux choses, qui méritent chacune une comparaison :

- **A.** une application web classique : le site interroge sa base en SQL, une recherche plein texte, et au mieux
  un chatbot à arbre de décision ou une FAQ ;
- **B.** l'idée qui vient vite quand on ajoute un LLM : le laisser écrire du SQL sur la base de Drupal
  (*text-to-SQL*).

### Ce que fait cette architecture

```mermaid
flowchart LR
    D[(Base Drupal)] --> CMS[Drupal<br/>droits, révisions, workflow]
    CMS -->|JSON:API, contenus publiés| N[Contenus en mémoire]
    CMS -->|JSON:API| I[(Index vectoriel<br/>dérivé, reconstructible)]
    N --> T[Outils typés<br/>et bornés]
    I --> T
    T <-->|tool calling| AG[Agents]
```

Drupal reste la source de vérité et le seul à toucher sa base. Les agents lisent par l'API officielle du CMS et
agissent par des outils dont chaque argument est typé et validé. L'index vectoriel est une copie dérivée, jetable,
reconstruite en quelques secondes.

### Face à A : application classique avec SQL et recherche plein texte

| Besoin | Base de données et SQL | Cette architecture |
|---|---|---|
| Question formulée librement (« ma fille mange à la cantine, combien je paie avec un QF de 800 ? ») | La recherche plein texte trouve des mots, pas une réponse. L'usager lit la page et applique lui-même la grille. | L'agent trouve la section « Tarifs », applique le quotient familial et donne le montant, avec la source. |
| Vocabulaire de l'usager différent de celui du site (« ramassage des vieux meubles » / « encombrants ») | Synonymes à maintenir à la main | La recherche sémantique rapproche les sens |
| Informations contradictoires entre deux pages | Invisible : chaque page est servie telle quelle | Les extraits portent leur date ; l'agent applique la plus récente et signale l'autre |
| Démarche en plusieurs échanges (signalement, puis nom, puis e-mail) | Formulaire fixe | Conversation ; le code vérifie quand même chaque champ avant l'écriture |
| Contrôle éditorial (pages obsolètes, contradictions) | Requêtes SQL possibles sur les dates ; rien sur le sens | Contrôles calculés par le code, plus lecture comparée par le modèle |
| Nouveau type de question | Développer un écran ou une requête | Souvent rien : les outils sont génériques (chercher, filtrer, lire) |

Ce que l'architecture classique fait mieux, et qu'il faut dire honnêtement :

- **le coût et la latence** : une requête SQL prend quelques millisecondes ; un tour d'agent, plusieurs secondes
  sur un GPU ;
- **le déterminisme** : la même requête donne le même résultat ; un modèle peut varier ;
- **l'exactitude des agrégats** : compter, sommer, joindre sur des millions de lignes est le métier d'une base
  relationnelle. Un LLM ne doit pas le faire à sa place.

C'est pourquoi la démo ne remplace pas le calcul par le modèle : tout ce qui est exact (horaires, dates,
ancienneté, numéros de suivi, validation) est fait en code, et le modèle s'occupe de comprendre et de formuler.
L'architecture agentique complète le site, elle ne le remplace pas.

### Face à B : laisser le LLM écrire du SQL sur la base de Drupal

C'est l'alternative la plus tentante et la plus risquée.

| Critère | Text-to-SQL sur la base Drupal | Outils sur JSON:API |
|---|---|---|
| Schéma à comprendre | Une table par champ (`node__body`, `node__field_service`...), révisions, langues, `node_field_data` : jointures complexes, faciles à rater | Des documents déjà assemblés, un contenu par objet |
| Droits d'accès | Contournés : la base contient brouillons, contenus non publiés, comptes utilisateurs | Ceux de Drupal : un visiteur anonyme ne voit que le publié |
| Sécurité | Il faut un compte en lecture seule, une liste blanche de tables, une analyse des requêtes ; l'injection par le prompt devient de l'injection SQL | Le modèle ne fournit que des arguments typés (enum, dates, formats), validés avant l'exécution |
| Écriture | Un `INSERT` mal formé, ou contourner la logique métier du CMS | Une action dédiée, avec ses règles en code (verrou, numérotation, délai, validation) |
| Recherche dans le texte | `LIKE '%cantine%'` sur du HTML | Recherche sémantique par section |
| Évolution | Une mise à jour de Drupal peut changer le schéma | JSON:API est un contrat stable |
| Portabilité | Liée à MySQL et au schéma Drupal | Le même découpage se transpose à Ibexa, Salesforce ou tout CMS doté d'une API |
| Explication en démo | « Le modèle a écrit cette requête » : difficile à valider pour un public métier | « L'agent a cherché ici, lu cette page, et le harness a vérifié ses liens » |

Le text-to-SQL a sa place : un outil d'analyse interne, sur un entrepôt de données au schéma documenté, en lecture
seule, pour des utilisateurs qui savent valider un résultat. Ce n'est pas le cas d'un assistant public sur le site
d'une collectivité.

### Les bénéfices, en résumé

1. **Le CMS reste maître.** Droits, publication, révisions et workflow éditorial restent ceux de Drupal. Les
   agents sont un client de son API comme le site React.
2. **Une surface d'action bornée.** Neuf outils typés plutôt qu'un langage de requête ouvert : on sait exactement
   ce que les agents peuvent lire et écrire, et chaque argument est validé.
3. **Des réponses vérifiables.** Chaque réponse cite ses sources, chaque lien est vérifié, chaque étape est dans la
   trace Langfuse.
4. **Une couche de données dérivée et jetable.** L'index se reconstruit depuis Drupal ; il n'y a pas de seconde
   base à synchroniser à la main.
5. **Un modèle interchangeable.** API compatible OpenAI : LM Studio en local, vLLM ou un hébergeur français en
   production, sans toucher au code. Pour le secteur public, les données peuvent rester sur l'infrastructure de
   la collectivité.
6. **Une transposition directe vers MCP.** Les outils exposent des capacités du CMS (chercher, lire, filtrer,
   créer), pas des réponses toutes faites : c'est exactement la forme d'un serveur MCP pour Drupal.

## 16. Limites connues et évolutions pour la production

| Limite dans la démo | En production |
|---|---|
| Index entièrement reconstruit à la demande (`POST /api/reindex`), recherche vectorielle seule | Mise à jour incrémentale sur l'enregistrement d'un contenu (hook Drupal ou webhook), et recherche hybride : plein texte de PostgreSQL et vecteurs, fusionnés par RRF |
| Mémoire `MemorySaver` en mémoire, perdue au redémarrage, un seul processus | Checkpointer Postgres ou Redis de LangGraph |
| Limite de débit en mémoire | Limite au niveau de la passerelle (nginx, API gateway) ou dans Redis |
| CRM dans un fichier JSON | Connecteur vers le vrai CRM (Salesforce Service Cloud), avec le même schéma `Demande` en entrée |
| Contenus lus en anonyme uniquement | Authentification JSON:API (OAuth) pour le copilote éditorial, qui pourrait lire les brouillons |
| Fermetures lues dans le texte des actualités (titre « fermeture », période « du … au … ») | Champ structuré dans Drupal (dates de fermeture, service concerné) |
| Questions, noms et e-mails envoyés en clair à Langfuse | Masquage avant l'envoi (paramètre `mask` du SDK) et durée de conservation |
| Évaluation lancée à la main (`./run.sh eval`, 21 conversations) | Jeu enrichi avec les questions réelles notées 👎, rejoué à chaque changement de prompt ou de modèle |
| Le copilote propose, le contributeur recopie | Création de révisions en brouillon dans Drupal, soumises au workflow de validation |

## 17. Questions fréquentes

**Pourquoi LangGraph plutôt qu'un simple agent LangChain ?**
Les deux sont utilisés, chacun à sa place. LangGraph porte le graphe extérieur, explicite : le routeur, les modes, le
hors-sujet. LangChain (`create_agent`) fournit la boucle de chaque agent, et ses middlewares donnent un point d'insertion
précis aux garde-fous. La mémoire par fil (checkpointer) et le streaming par nœud (`stream_mode="updates"`) sont fournis. Le
graphe tient en une fonction de vingt lignes, lisible par toute l'équipe.

**Pourquoi un routeur et plusieurs agents, et pas un seul agent avec tous les outils ?**
Un modèle de 12 à 14B choisit mal au-delà de trois ou quatre outils. Le routeur est un appel court en sortie
structurée ; chaque agent a ensuite un prompt et des outils réduits. Le routeur est aussi l'endroit où l'on
bloque le hors-sujet sans dépenser un tour d'agent.

**Comment évitez-vous les hallucinations ?**
Par couches : outils qui renvoient des faits datés et sourcés ; prompts qui interdisent d'inventer et imposent de
citer ; recherche de repli quand le modèle répond sans avoir lu ; liens et téléphones vérifiés contre les contenus réels ;
arguments validés par schéma ; provenance de l'e-mail vérifiée. Aucune couche n'est parfaite, l'ensemble rend
l'erreur rare et visible dans la trace.

**Que se passe-t-il si le modèle renvoie n'importe quoi au routeur ?**
La sortie est contrainte par le schéma côté serveur, puis validée par Pydantic. Si elle reste inexploitable, ou si
le serveur ne répond pas, des règles choisissent la route, et le garde-fou `routage_de_secours` apparaît dans la
trace. Un test couvre les deux cas.

**Pourquoi pas un modèle de décision comme Jev pour le routeur ?**
Le routage est une décision fermée, donc un bon candidat : Jev (TypeSafe) choisit parmi des options et renvoie des
probabilités, sans générer de texte. On pourrait demander une précision à l'usager quand la confiance est basse, alors que
`routage_de_secours` ne réagit qu'à une sortie inexploitable. Mais Jev est un service hébergé : les questions des usagers
sortiraient de la machine. En production, je le comparerais au LLM actuel, sous réserve de l'hébergement des données, avec
un jeu d'évaluation enrichi de questions ambiguës.

**Et si le modèle passe de mauvais arguments à un outil ?**
Le middleware `ArgumentsRefuses` valide avec le schéma Pydantic avant d'exécuter. Le modèle reçoit un message en français qui dit
quel champ est faux et ce qui est attendu, et il corrige. Vérifié en réel : « trottoir » corrigé en
« encombrants ».

**Avez-vous utilisé les middlewares de LangChain ?**
Oui, mes garde-fous sont des middlewares : du code placé entre l'agent et le modèle, ou entre l'agent et un outil. J'ai
choisi `wrap_model_call` parce qu'il permet de corriger la réponse avant qu'elle n'entre en mémoire, et de rappeler le modèle
si nécessaire ; `wrap_tool_call` refuse un appel d'outil dont les arguments sont faux. Explication pas à pas et exemples de
code dans la [partie 7](#comprendre-les-middlewares-pas-à-pas).

**Pourquoi pas Deep Agents de LangChain pour les garde-fous ?**
Deep Agents est une surcouche de `create_agent` : les garde-fous personnalisés s'y écrivent avec les mêmes middlewares, et
les règles métier resteraient à notre charge. Il ajoute surtout des outils par défaut (fichiers, sous-agents), alors
qu'un petit modèle choisit mal au-delà de trois ou quatre outils. Il vise les tâches longues et autonomes, par exemple un
audit complet du site avec planification et rapport.

**Les skills de LangChain seraient-ils utiles ?**
Un skill est un fichier `SKILL.md` dont l'agent ne voit d'abord que le nom et la description, et qu'il charge au besoin. C'est
utile quand un agent a trop de spécialités pour un seul prompt. Ici, le routeur et les agents spécialisés jouent déjà ce
rôle, de façon plus prévisible avec un petit modèle, qui pourrait oublier de charger le bon skill. Je les introduirais pour
le copilote éditorial, par exemple une charte de rédaction par collectivité. Un skill reste une consigne : il ne remplace
pas un garde-fou.

**Pourquoi la recherche vectorielle et pas la recherche de Drupal ?**
La recherche de Drupal (Search API) est lexicale par défaut ; les usagers n'emploient pas les mots du site. En
production, la bonne cible est hybride : Search API avec un moteur qui combine lexical et vectoriel. Le découpage
par section et les filtres sur les métadonnées se transposent tels quels.

**Où votre recherche échoue-t-elle, et que changerait une recherche hybride ?**
Exemple mesuré : la recherche `cerfa 15725`, sans autre mot. La bonne page est `/demarches/pacs`, la seule du site qui
contient ce numéro. Elle arrive au 18e rang sur 113 extraits ; `search_site` n'en transmet que 6, le modèle ne la voit
donc jamais.

| Rang | Page trouvée | Similarité |
|---|---|---|
| 1 | `/demarches/cimetiere` | 0,326 |
| 2 | `/faq/objet-perdu` | 0,324 |
| 3 | `/securite/police-municipale` | 0,322 |
| 4 | `/petite-enfance/creches` | 0,315 |
| 5 | `/solidarite/ccas` | 0,312 |
| 6 | `/publications/valmont-le-mag-56` | 0,311 |
| **18** | **`/demarches/pacs`** | **0,291** |

- **La cause** : les embeddings comparent le sens, et un numéro de formulaire n'en a presque pas. Les scores sont bas et
  serrés : aucune page ne se détache.
- **Le contexte aide** : la même page est 4e pour « À quoi sert le formulaire cerfa 15725 ? », 3e pour « formulaire cerfa
  n° 15725 » et 1re (0,625) pour « Quel formulaire cerfa pour un PACS ? ». L'agent peut donc réussir s'il reformule.
- **La solution** : ajouter une recherche plein texte (`tsvector`, fourni par le PostgreSQL déjà utilisé) et fusionner les deux
  classements par RRF. Le plein texte devrait trouver ce numéro directement, puisqu'une seule page le contient ; les vecteurs
  gardent l'avantage sur les reformulations (« vieux canapé » pour « encombrants »).
- **Pourquoi ce n'est pas fait** : sur 20 requêtes annotées, le Recall est déjà de 0,93, et c'est le seul échec complet. En
  production, avec beaucoup de numéros, de sigles et de références, l'hybride deviendrait prioritaire. Le même jeu dirait
  s'il apporte un gain.

*La même recherche dans l'assistant, vue dans Langfuse.* Trace `e581beb466ac51235f11ab0bfec2bed6` du 31 décembre 2026 (elle
disparaît si Langfuse est remis à zéro : reposer alors la question `cerfa 15725`).

| Étape | Ce que montre la trace |
|---|---|
| Routeur | Choisit `info` |
| Modèle | Appelle `search_site` avec `cerfa 15725`, sans reformuler |
| `search_site` | Renvoie 7 blocs : les 6 extraits du tableau ci-dessus, dans le même ordre, et `/actualites/plan-grand-froid`, ajoutée par `actualite_plus_recente` après la page du CCAS |
| Modèle | Répond qu'il ne trouve rien sur le site et oriente vers l'accueil de la mairie |

- **La page du 18e rang n'est pas dans la trace, et c'est normal** : les 113 extraits sont classés, mais seuls les 6 premiers
  sont renvoyés. Le rang 18 a été obtenu à part, avec une recherche sans cette limite.
- **L'échec vient de la recherche, pas du modèle** : il n'a jamais reçu la bonne page, et il n'a rien inventé.
- **La réponse est pourtant fausse pour l'usager** : le numéro figure bien sur le site.
- **La trace seule ne révèle pas l'erreur** : elle ne contient ni la page manquée, ni les scores de similarité. Seul le jeu
  annoté (`evals/recherche.json`) dit ce qui aurait dû être trouvé.

À montrer : d'abord la trace (le symptôme), puis `python scripts/evaluer_recherche.py pacs-cerfa --detail` (la cause). Le
script est reproductible (bge-m3) ; dans l'assistant, le modèle peut reformuler la question et masquer l'échec.

**Pourquoi ne pas utiliser un découpeur de LangChain ?**
Le CMS fournit déjà la structure éditoriale : une section, un extrait. Sur des documents sans titres, le point de départ
serait le découpage récursif, et le sémantique seulement si l'évaluation montre un gain. Sur des PDF, on choisit
d'abord l'extracteur, ensuite le découpeur. Détails dans la partie 8.

**Pourquoi un cache, Drupal n'est-il pas assez rapide ?**
Le cache n'est pas là parce que Drupal est lent. Il évite de relire tout le site à chaque requête, protège la démo
d'une panne et garde les outils cohérents avec l'index. En production, il serait remplacé par des requêtes ciblées et
une invalidation à la publication.

**Pourquoi PostgreSQL plutôt qu'une base vectorielle dédiée ?**
À cette échelle, une base dédiée n'apporte rien. pgvector donne la recherche vectorielle dans une base que les
équipes savent déjà sauvegarder, surveiller et sécuriser, avec les filtres en SQL et le plein texte pour
l'hybride. Sur le poste de démo, elle coûte une trentaine de Mo, quand le LLM et les embeddings occupent une dizaine de Go. Tout passe par
`index.search()` : changer de moteur ne toucherait que `server/knowledge/vector_store.py`.

**Comment savez-vous que ça marche ?**
Près de 300 tests hors ligne pour le code et le harness. Pour la qualité des réponses : un jeu de 21 conversations joué
avec le vrai modèle (`./run.sh eval`), dont les scores se comparent dans Langfuse, le scénario de démo et le retour
👍 / 👎 des usagers. Le jeu est petit : l'étape suivante est de l'enrichir avec de vraies questions et de le rejouer
automatiquement.

**Pourquoi un modèle local ?**
Pour la démonstration : aucune donnée ne sort de la machine. Pour le secteur public, c'est souvent une exigence.
Le code parle l'API compatible OpenAI : passer à vLLM sur un serveur de la collectivité, ou à un hébergeur
français, ne demande que de changer l'adresse dans `.env`.

**Comment passeriez-vous à l'échelle ?**
L'API est sans état, sauf la mémoire des conversations et la limite de débit : les deux passent dans Redis ou
Postgres. Le LLM se sert avec vLLM (traitement par lots, plusieurs requêtes en parallèle). L'index passe dans le
moteur de recherche du site.

**Qu'est-ce qui changerait avec MCP ?**
Les outils deviendraient un serveur MCP pour Drupal, réutilisable par d'autres clients (un assistant de
développement, un autre agent). Le découpage resterait le même, puisqu'il expose déjà des capacités du CMS et
non des réponses.

**Quelle place pour l'humain ?**
Le copilote éditorial propose et le contributeur décide : rien n'est publié sans validation. Côté usager,
l'assistant oriente vers l'accueil de la mairie quand l'information n'est pas sur le site, et les demandes
arrivent dans le CRM, traitées par des agents municipaux.
