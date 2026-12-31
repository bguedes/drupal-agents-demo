# Agents IA sur un site Drupal, avec un LLM open weight en local

Démo multi-agents (LangGraph) sur les contenus du site Drupal fictif de la **Ville de Valmont-sur-Seine**.
Le LLM tourne sur le poste avec **LM Studio** (ou tout serveur à l'API compatible OpenAI) : aucune donnée ne sort de la machine.

Pour comprendre le code module par module, et la comparaison avec une architecture base de données et SQL :
[guide du code](docs/guide-du-code.md).

- [Le cas d'usage](#le-cas-dusage)
- [Démarrage rapide](#démarrage-rapide)
- [Étape 1 : préparer le serveur de modèles](#étape-1--préparer-le-serveur-de-modèles) (LM Studio)
- [Étape 2 : lancer la démo avec Docker Compose](#étape-2--lancer-la-démo-avec-docker-compose)
- [Le copilote dans le back-office Drupal](#le-copilote-dans-le-back-office-drupal) (module `valmont_copilote`)
- [Lancer sans Docker](#lancer-sans-docker)
- [Site public React](#site-public-react) et [API FastAPI](#api-fastapi)
- [Traçabilité avec Langfuse](#traçabilité-avec-langfuse) et [évaluation des agents](#évaluer-les-agents-avec-le-vrai-modèle)
- [Scénario de démonstration](#scénario-de-démonstration-5-minutes)
- [Dépannage](#dépannage)
- [Architecture](#architecture) et [conception des outils](#conception-des-outils)
- [Données de démonstration](#données-de-démonstration) et [brancher un vrai Drupal](#brancher-un-vrai-drupal)

## Le cas d'usage

Une collectivité a un site Drupal riche (démarches, actualités, FAQ). Deux problèmes classiques :
les usagers ne trouvent pas l'information, et le site se dégrade avec le temps (pages obsolètes, informations
contradictoires entre une page et une actualité).

La démo propose deux assistants branchés sur les mêmes contenus Drupal :

| Mode | Pour qui | Ce que font les agents |
|---|---|---|
| **Assistant citoyen** (front-office) | Les usagers du site | Un routeur oriente vers l'agent **Info** (réponses à partir du site, horaires, sources citées) ou l'agent **Démarches** (crée un signalement dans un CRM simulé, type Salesforce Service Cloud, et donne un numéro de suivi). Les questions hors sujet sont écartées. |
| **Copilote éditorial** (back-office) | Les contributeurs du site | Repère les contenus obsolètes et sans meta description, détecte les **informations contradictoires** entre pages, audite une page et propose une réécriture en langage clair (inspirée du FALC), soumise à validation humaine. |

Le site fictif compte 63 contenus et un historique de demandes. Il contient volontairement des défauts
à faire détecter par le copilote : voir [Données de démonstration](#données-de-démonstration).

## Démarrage rapide

Pour ceux qui ont déjà Docker Desktop et LM Studio, avec Gemma 4 12B et bge-m3 téléchargés et le serveur
démarré (onglet Developer > Start Server) :

```bash
python3 scripts/init_env.py     # crée .env et ses secrets locaux (une seule fois)
docker compose up --build
# site public et assistant : http://localhost:8082     API : http://localhost:8000/docs
# Drupal : http://localhost:8081 (admin / admin)     traces Langfuse : http://localhost:3000
```

Le premier lancement prend 5 à 10 minutes (construction des images, installation de Drupal).
Le détail de chaque étape suit.

## Étape 1 : préparer le serveur de modèles

Il faut deux modèles :
- un **modèle de chat** qui sait appeler des outils (*tool calling*) : c'est lui qui fait raisonner les agents ;
- un **modèle d'embeddings** multilingue : il sert à la recherche dans les contenus du site.

### Quels modèles choisir (Mac avec 18 Go de mémoire utilisable)

| Modèle de chat | Taille (4 bits) | Quand le choisir |
|---|---|---|
| **Gemma 4 12B** (recommandé) | ~7 Go | Le plus fiable sur les faits au comparatif de décembre 2026 (5 questions éditoriales sur 6 justes, contre 3 pour Qwen2.5 14B), et le plus léger : de la marge avec Docker lancé. |
| Qwen2.5 14B Instruct | ~8,5 Go | Recommandé jusqu'en décembre 2026. Appels d'outils fiables, mais listes incomplètes, et il a inventé un résultat d'outil au comparatif. |
| Ministral 3 14B Instruct | ~7 Go | Modèle de Mistral AI (argument souveraineté), meilleure rédaction en langage clair, mais invente plus de détails au comparatif. |
| Mistral Nemo Instruct 12B | ~7 Go | Plus léger et plus rapide. Modèle de Mistral AI : argument souveraineté. Appels d'outils un peu moins fiables. |
| Mistral Small 3.2 24B Instruct | ~15 Go | Meilleure qualité, mais très serré en mémoire : contexte limité à 4096, autres applications fermées. |

| Modèle d'embeddings | Taille | Remarque |
|---|---|---|
| **bge-m3** (recommandé) | ~1,2 Go | Multilingue, très bon en français. |
| nomic-embed-text v1.5 | ~0,3 Go | Repli possible, surtout entraîné sur l'anglais. Fourni d'office avec LM Studio. |

Budget avec la configuration recommandée : environ 7 Go pour le chat, 1,5 Go pour un contexte de 8 000 tokens
et 1,2 Go pour les embeddings, soit **environ 10 Go**.

Les modèles plus petits (7-8B) fonctionnent, mais se trompent plus souvent d'outil ou d'arguments.

### Installer LM Studio

1. Installer LM Studio depuis [lmstudio.ai](https://lmstudio.ai). Sur Mac, choisir de préférence les versions
   **MLX** des modèles, plus rapides sur puce Apple ; les versions GGUF fonctionnent aussi.
2. Télécharger les modèles (onglet **Discover**, la loupe) :
   - chat : chercher `Gemma 4 12B` et prendre une quantification **4 bits** (MLX 4bit ou GGUF Q4_K_M) ;
   - embeddings : chercher `bge-m3` (une version GGUF). À défaut, `nomic-embed-text-v1.5` est déjà installé.
3. Démarrer le serveur : onglet **Developer**, bouton **Start Server**. Il écoute sur le port 1234.
   Activer **Just-in-Time model loading** dans les réglages du serveur : les modèles se chargent à la première requête.
   Sinon, charger les deux modèles à la main.
4. **Régler la longueur de contexte à 8192** au chargement du modèle de chat (paramètre *Context Length*).
   La valeur par défaut, souvent 4096, est trop courte pour les agents.
5. Relever les identifiants exacts des modèles, qui varient selon la version téléchargée :
   ```bash
   curl http://localhost:1234/v1/models
   # ou, avec l'outil en ligne de commande de LM Studio :
   lms ls
   ```
6. Reporter les identifiants dans `.env` (valeurs par défaut ci-dessous) :
   ```
   LLM_MODEL=google/gemma-4-12b
   EMBED_MODEL=text-embedding-bge-m3
   ```

### Un autre serveur de modèles

La démo parle l'API compatible OpenAI (`/v1/chat/completions` avec outils et sortie structurée, `/v1/embeddings`),
le standard de fait : seule l'adresse change dans `.env`, pas le code. LM Studio est le choix par défaut parce
qu'il s'installe en quelques clics sous Windows et Mac.

| Serveur | Dans `.env` |
|---|---|
| Ollama | `LLM_BASE_URL=http://localhost:11434/v1`, `LLM_MODEL=qwen2.5:14b`, `EMBED_MODEL=bge-m3`. Régler la taille du contexte côté serveur (`OLLAMA_CONTEXT_LENGTH=8192`) : son API OpenAI ne permet pas de la choisir par requête, et des extraits seraient tronqués. |
| vLLM, llama.cpp (`llama-server`), serveur Linux avec GPU | `LLM_BASE_URL=http://<serveur>:8000/v1` |
| Service hébergé (Mistral, hébergeur français...) | `LLM_BASE_URL`, `LLM_API_KEY` et les noms de modèles du fournisseur |

Avec Docker, l'adresse vue des conteneurs se règle avec `DOCKER_LLM_BASE_URL`
(par défaut `http://host.docker.internal:1234/v1`).

## Étape 2 : lancer la démo avec Docker Compose

Prérequis : [Docker Desktop](https://www.docker.com/products/docker-desktop/) lancé, avec au moins 4 Go de mémoire
alloués (Settings > Resources), et le serveur de modèles de l'étape 1.

```bash
python3 scripts/init_env.py   # si ce n'est pas déjà fait, puis reporter les identifiants des modèles dans .env
docker compose up --build
```

Ce que lance Docker Compose :

| Service | Port | Rôle |
|---|---|---|
| `db` | (interne) | Base MariaDB de Drupal. |
| `drupal` | **8081** | Vrai Drupal 11. Au premier démarrage, il s'installe tout seul : profil standard, modules JSON:API et Serialization, types de contenu et champs de la démo, import des 63 contenus fictifs. |
| `vectordb` | 5433 (machine seulement) | PostgreSQL et pgvector : index vectoriel des agents. |
| `api` | **8000** | API FastAPI et agents (`server/`). Attend que Drupal réponde, indexe ses contenus via JSON:API, puis démarre. |
| `front` | **8082** | Site public React de la ville, avec l'assistant citoyen. |
| `langfuse-web` | **3000** | Langfuse, traçabilité des agents. Compte de démo `demo@valmont.test`, mot de passe dans `.env` (`LANGFUSE_INIT_USER_PASSWORD`). Avec lui, en interne : `langfuse-worker`, Postgres, ClickHouse, Redis et MinIO (`docker/langfuse/compose.yml`). |

**Premier lancement : 5 à 10 minutes.** Docker construit les images (téléchargement de Drupal et de Drush),
puis Drupal s'installe. Pour suivre l'avancement :

```bash
docker compose logs -f drupal    # "[demo] Drupal prêt" à la fin de l'installation
docker compose logs -f api       # "extraits indexés" quand la démo est prête
```

Les lancements suivants prennent quelques secondes : la base et la configuration de Drupal sont conservées
dans des volumes Docker.

Ensuite, ouvrir :
- **http://localhost:8082** : le site public de la ville et son assistant ;
- **http://localhost:3000** : les traces des agents dans Langfuse ;
- **http://localhost:8081** : le site Drupal. Back-office : http://localhost:8081/user/login, identifiant `admin`,
  mot de passe `admin` (modifiable avec `DRUPAL_ADMIN_PASSWORD` dans `.env`, avant le premier lancement).

Le LLM n'est **pas** dans un conteneur : sur Mac, Docker n'a pas accès au GPU de la puce Apple, et un LLM y
serait 5 à 10 fois plus lent. Les conteneurs joignent LM Studio sur la machine via `host.docker.internal`.

Les liens donnés dans les réponses pointent vers le Drupal de la démo (http://localhost:8081/...). Pour une autre
adresse, renseigner `DOCKER_SITE_URL` dans `.env`.

### Le Drupal de la démo

| Type de contenu | Nom machine | Champs |
|---|---|---|
| Page démarche | `page` | Corps, Service (`field_service`), Horaires (`field_horaires`), Meta description (`field_meta_description`), Étiquettes (`field_tags`) |
| Actualité | `article` | Corps, Meta description, Étiquettes |
| FAQ | `faq` | Réponse (corps), Étiquettes |
| Événement | `evenement` | Date de début (`field_date_debut`, obligatoire), Date de fin (`field_date_fin`), Lieu (`field_lieu`, obligatoire), Catégorie (`field_categorie`), Description (corps), Meta description, Étiquettes |
| Publication | `publication` | Numéro (`field_numero`, obligatoire), Période couverte (`field_periode`), Date de parution (`field_date_parution`, obligatoire), Sommaire (corps), Meta description, Étiquettes |

Les étiquettes sont des termes de la taxonomie « Tags ». Les contenus gardent leurs alias d'URL et leurs dates de
mise à jour d'origine, pour que l'audit de fraîcheur fonctionne. La liste des contenus est dans
**Contenu** (http://localhost:8081/admin/content).

C'est un vrai Drupal : on peut modifier un contenu dans le back-office, puis lancer `./run.sh reindex` pour que
les agents en tiennent compte. Voir l'étape 12 du [scénario](#scénario-de-démonstration-5-minutes).

L'installation est faite par `docker/drupal/entrypoint.sh`, qui appelle `setup.php` (types de contenu, champs,
affichages, permissions) et `import.php` (contenus). Ces deux scripts servent aussi de référence pour préparer un
autre site Drupal. Ils sont idempotents : quand la démo ajoute des types de contenu, le marqueur versionné
(`.demo-ready-v2`) les fait rejouer une fois sur un Drupal déjà installé, sans toucher aux contenus existants
(`docker compose up -d --build drupal`).

### Le copilote dans le back-office Drupal

Le module `valmont_copilote` (`docker/drupal/modules/`), activé au démarrage du conteneur, met le copilote éditorial
là où travaillent les contributeurs :

- **Contenu > Copilote éditorial** (http://localhost:8081/admin/content/copilote) : un chat, et la liste des contenus
  anciens ou sans meta description, calculée par Drupal sans IA ;
- **Modifier un contenu > Auditer cette page** : l'audit s'ouvre dans un panneau à côté du formulaire. Le bouton
  « Vérifier la cohérence avec le site » compare la page aux autres contenus ;
- **Relire le site** : à utiliser après avoir enregistré une correction (équivalent de `./run.sh reindex`).

Le module est en **lecture seule** : aucune de ses routes n'écrit dans les contenus. Il lit la version publiée et
enregistrée, pas les modifications en cours. L'accès demande la permission « Utiliser le copilote éditorial », donnée
au rôle *Content editor*. Drupal relaie les questions à l'API : le jeton `API_ADMIN_TOKEN` reste côté serveur.

Pour l'ajouter à une démo déjà installée, sans toucher aux contenus : `docker compose up -d --build drupal`.

Configuration, dépannage et installation sur un autre site Drupal :
[README du module](docker/drupal/modules/valmont_copilote/README.md).

### Commandes utiles

```bash
docker compose up -d --build     # en arrière-plan
docker compose up -d api         # après une modification de .env (recrée le conteneur)
docker compose down              # arrêter (les données sont conservées)
docker compose down -v           # arrêter et tout effacer : Drupal sera réinstallé au prochain lancement
```

Sur un serveur **Linux avec GPU NVIDIA**, le LLM peut tourner sur un serveur à l'API compatible OpenAI (vLLM,
Ollama) : voir [Un autre serveur de modèles](#un-autre-serveur-de-modèles).

## Lancer sans Docker

Prérequis : Python 3.11 ou plus récent (`brew install python@3.12`) et le serveur de modèles de l'étape 1.

```bash
python3 scripts/init_env.py   # crée .env, puis reporter les identifiants des modèles
./run.sh setup           # environnement Python, index
./run.sh api             # API et agents sur http://localhost:8000
./run.sh front           # site public sur http://localhost:5173 (dans un autre terminal)
```

Autres commandes :

```bash
./run.sh cli "Quels sont les horaires de la piscine ?"   # une question en ligne de commande
./run.sh cli --editorial                                 # conversation avec le copilote éditorial
./run.sh reindex                                         # relit Drupal et reconstruit l'index de l'API
./run.sh test                                            # tests sans LLM
./run.sh eval                                            # évaluation avec le vrai modèle, scores dans Langfuse
./run.sh carte                                           # carte en 2D de l'index vectoriel
```

Sans Docker, la démo lit par défaut l'export JSON:API local (`data/jsonapi/`). Pour lire le Drupal de la démo,
mettre `DRUPAL_BASE_URL=http://localhost:8081` dans `.env`.

## Site public React

Le dossier [`frontend/`](frontend/README.md) contient le site public de la ville (React, Vite et TypeScript),
avec l'assistant citoyen intégré. Il passe par l'API FastAPI `server/api/app.py`, qui sert les contenus Drupal
(actualités, alertes, démarches, agenda, magazine, pages) et l'assistant. Les règles d'affichage sont dans `server/knowledge/content.py`
et peuvent resservir aux agents.

- Avec Docker : `docker compose up --build`, puis http://localhost:8082 (API : http://localhost:8000/docs).
- Sans Docker : `./run.sh api` dans un terminal, puis `./run.sh front` dans un autre (http://localhost:5173).

### API FastAPI

| Route | Accès | Rôle |
|---|---|---|
| `GET /api/articles`, `/api/alerts`, `/api/demarches`, `/api/events`, `/api/publications`, `/api/content?alias=` | public | Contenus Drupal mis en forme pour le site (règles dans `server/knowledge/content.py`). |
| `POST /api/chat` | public (mode citoyen) | Un tour de conversation, diffusé en **SSE** : un événement par étape, puis la réponse. |
| `POST /api/feedback` | public | Retour 👍 / 👎 sur une réponse, enregistré comme score Langfuse. |
| `GET /api/health` | public | État de l'API et de la traçabilité. |
| `POST /api/chat` avec `"mode": "editorial"` | interne | Copilote éditorial. |
| `POST /api/reindex` | interne | Relit Drupal et reconstruit l'index, après une modification dans le back-office. |
| `GET /api/requests` | interne | Demandes du CRM simulé (elles contiennent des données personnelles). |

Les routes internes exigent l'en-tête `Authorization: Bearer <API_ADMIN_TOKEN>` (variable du `.env`) ; sans ce
jeton configuré, elles sont désactivées. Le flux SSE de `POST /api/chat` (corps : `question`, `mode`, `thread_id`
facultatif) envoie dans l'ordre :

| Événement | Données |
|---|---|
| `start` | `thread_id` (créé par le serveur s'il n'est pas fourni), `mode` |
| `route` | décision du routeur : `info`, `demarche` ou `hors_sujet` |
| `tool_call` / `tool_result` | outil appelé, avec ses arguments, puis son résultat (tronqué) |
| `guardrail` | garde-fou du harness déclenché : `recherche_de_repli`, `liens_retires`, `routage_de_secours`, `email_non_fourni`, `filtre_non_demande`, `actualite_plus_recente`, `appel_outil_repare`, `donnee_non_sourcee`, `telephone_corrige`, `date_corrigee`, `bloc_outil_retire` ou `lien_repare` |
| `answer` | réponse finale, `thread_id`, `trace_id` Langfuse ; `trace_url` pour la console interne seulement |
| `error` | message générique (le détail est dans les journaux du serveur) |

Les événements sont produits par le callback `on_event` de `run_turn`, celui qu'utilise aussi la ligne de commande (`server/api/chat_stream.py`).
Le site public n'affiche que l'étape en cours (« Consultation de l'agenda… ») ; les noms d'outils restent techniques.
Exemple : `curl -N -X POST localhost:8000/api/chat -H "Content-Type: application/json" -d '{"question": "Horaires de la mairie ?"}'`.

Limites connues, acceptables pour une démo : la limitation de débit (10 questions par minute) se fait par adresse
IP ; derrière le proxy nginx du site, tous les visiteurs partagent donc l'adresse du proxy. En production, lancer
uvicorn avec `--proxy-headers --forwarded-allow-ips=<adresse du proxy>`. Les questions et les arguments d'outils
(nom et e-mail d'une demande) sont envoyés à Langfuse : en production, les masquer (paramètre `mask` du SDK).

## Traçabilité avec Langfuse

Chaque tour de conversation devient une trace Langfuse (`server/core/tracing.py`) : routeur, agents, appels au LLM avec
leurs prompts et leurs jetons, outils avec leurs arguments et résultats.

| Dans Langfuse | Valeur |
|---|---|
| Session | identifiant de conversation (`thread_id`) : les tours d'un même échange sont regroupés |
| User | mode : `citoyen` ou `editorial` |
| Tags | mode, route choisie (`info`, `demarche`, `hors_sujet`), garde-fous déclenchés (`garde-fou:recherche_de_repli`) |
| Metadata | route et garde-fous ; une trace avec garde-fou est marquée `WARNING`, sauf `actualite_plus_recente` seul (complément de recherche, pas une correction) |
| Score `retour-usager` | 👍 = 1, 👎 = 0 : boutons sous chaque réponse du site public |

**Langfuse fait partie de la démo** : `docker compose up` le lance avec le reste (`docker/langfuse/compose.yml`,
adapté du compose officiel). Rien à configurer dans l'interface :

- `python3 scripts/init_env.py` tire au hasard, dans `.env`, les mots de passe des bases de Langfuse, les clés API
  du projet et le mot de passe du compte de démo. Aucun secret n'est écrit dans le code ni dans les fichiers compose,
  et le script ne remplace jamais une valeur existante.
- Au premier démarrage, Langfuse crée l'organisation, le projet `valmont-demo`, le compte `demo@valmont.test` et
  les clés API que l'application utilise (variables `LANGFUSE_INIT_*`).
- Seule l'interface est exposée (http://localhost:3000) ; les conteneurs de la démo joignent Langfuse par le réseau
  Docker (`http://langfuse-web:3000`). Version figée (`LANGFUSE_VERSION`, 4.101.0 par défaut), télémétrie coupée.
- Les traces sont des données de démonstration : `docker compose down -v` les efface avec le reste. Pour n'effacer
  qu'elles : [remettre Langfuse à zéro](#remettre-langfuse-à-zéro-avant-une-démonstration).
- Environ 1,5 Go de mémoire et 30 secondes de démarrage de plus. Le code reste tolérant : si Langfuse ne répond pas,
  ou sans clés, la démo fonctionne comme avant. Pour un Langfuse extérieur : `DOCKER_LANGFUSE_BASE_URL` dans `.env`.

Pour retrouver les tours à garde-fou : **Tracing**, filtres « Is Root Observation = True » et
« Trace Tags = garde-fou:recherche_de_repli » (Langfuse v4 range les tags par observation), ou le niveau `WARNING`
(sauf `actualite_plus_recente`, au niveau normal).

Chaque garde-fou déclenché est aussi une observation de type `guardrail` dans l'arbre de la trace, sous l'étape où il
agit (`model`, `tools` ou `routeur`) : en entrée ce que le modèle avait produit, en sortie ce que le harness en a fait.
Un appel d'outil refusé par son schéma y apparaît sous le nom `arguments_refuses` (observation seulement, sans tag).

SDK Langfuse **v5** : il exige un serveur Langfuse 4.59 ou plus récent et Python 3.11 ou plus. Les valeurs de métadonnées sont envoyées encodées en JSON.
Les tests n'envoient jamais rien à Langfuse (`tests/conftest.py` vide les clés).

### Même question, deux traces différentes

Poser deux fois la même question **dans la même conversation** ne donne pas la même trace. Exemple constaté avec
« Combien coûte la cantine pour un quotient familial de 1 500 euros ? » :

| | 1re fois (sans `WARNING`) | 2e fois, même conversation (`WARNING`) |
|---|---|---|
| Historique | vide | la question et la réponse précédentes |
| 1er appel au modèle | demande `search_site` | recopie sa réponse précédente, sans appeler d'outil |
| Qui lance la recherche | le modèle, exécutée par l'étape `tools` de l'agent | le harness, pendant l'étape `model` de l'agent |
| Garde-fous | `actualite_plus_recente` | `recherche_de_repli` et `actualite_plus_recente` |
| Sous `agent_info` dans la trace | `model` → `tools` → `model` | une seule étape `model` (modèle, `search_site`, modèle) |
| Réponse finale | 3,80 euros (tranche C) | identique |

- **Pourquoi le `WARNING`** : `recherche_de_repli` se déclenche quand le modèle s'apprête à répondre sans avoir
  cherché sur le site **pendant ce tour** (`needs_fallback_search`, `server/agents/guardrails.py`) : les recherches des tours
  précédents ne comptent pas. Ce garde-fou corrige le modèle, la trace passe donc en `WARNING`.
  `actualite_plus_recente` ne fait que compléter une recherche : il ne déclenche pas de `WARNING` à lui seul.
- **Pourquoi l'arbre diffère** : le middleware `RechercheDeRepli` (`server/agents/harness.py`) appelle `search_site` à
  l'intérieur de l'étape `model`, puis relance le modèle, sans passer par l'étape `tools`. Le tour est aussi plus long,
  car le premier appel au modèle traite un contexte plus long et sa réponse est ensuite refaite.
- **Ce n'est pas une erreur** : la réponse est revérifiée sur le site au lieu d'être reprise de l'historique.

Pour comparer deux exécutions, cliquer sur **Recommencer** dans l'assistant entre les deux, ou ouvrir un nouvel
onglet : l'identifiant de conversation est gardé dans le `sessionStorage` de l'onglet. Même à température 0, un
modèle local peut varier légèrement d'une exécution à l'autre. À l'inverse, reposer la question dans la même
conversation montre `recherche_de_repli` en action.

### Évaluer les agents avec le vrai modèle

Les tests simulent le LLM : ils vérifient le code, pas la qualité des réponses. `./run.sh eval` joue 21 conversations
de référence avec le vrai modèle et envoie les scores à Langfuse.

```bash
./run.sh eval                             # tout le jeu : compter une dizaine de minutes avec un modèle local
./run.sh eval piscine-fermeture           # une ou plusieurs questions
./run.sh eval --nom "prompt Info v2"      # nommer l'exécution, pour la comparer à une autre
./run.sh eval --local                     # sans Langfuse
```

- **Le jeu** est dans `evals/questions.json` : pour chaque question, la route, les faits, les pages et les outils
  attendus. Il couvre les trois agents, les contradictions du site, les informations absentes, un signalement sans
  e-mail, le hors-sujet et une tentative de détournement.
- **Les scores** (`route`, `faits`, `sources`, `outils`, `interdits`, puis `reussite`) sont calculés par du code, donc
  identiques pour une même réponse. `garde_fous` compte les corrections du harness : il montre lesquelles restent
  utiles quand on change de modèle.
- **Dans Langfuse** : jeu de données `valmont-reference`, une expérience par exécution, à comparer entre elles. Chaque
  question donne sa trace complète, dans l'environnement `sdk-experiment`, à part de celles de la démo.
- **Conditions fixes** : contenus de `data/jsonapi`, date du 22/12/2026, CRM temporaire. Le Drupal et le CRM de la démo
  ne sont ni lus ni modifiés.
- **Limite** : les faits sont cherchés mot à mot, avec quelques variantes. Une réponse juste mais formulée autrement
  peut être notée 0 : lire la trace avant de conclure, puis compléter les variantes.

### Évaluer la recherche seule

`./run.sh eval-recherche` mesure la recherche vectorielle sans le modèle de chat : si une réponse est mauvaise, on sait
si la bonne page était au moins parmi les extraits donnés au modèle.

```bash
./run.sh eval-recherche                   # les 20 requêtes
./run.sh eval-recherche pacs-cerfa --detail   # une requête, avec les pages trouvées dans l'ordre
```

- **Le jeu** est dans `evals/recherche.json` : pour chaque requête, les pages utiles, notées 3 (répond, à jour),
  2 (complète la réponse) ou 1 (sur le sujet, mais périmée).
- **Les métriques** portent sur les 6 extraits que `search_site` donne au modèle, ramenés à leurs pages. Recall : part
  des pages notées 2 ou 3 trouvées. MRR : rang de la première d'entre elles. NDCG : qualité de l'ordre.
- **Résultat du 31 décembre 2026** (`bge-m3`) : Recall 0,93, MRR 0,87, NDCG 0,88
  ([détail par requête](evals/resultats-recherche.md)). La requête `cerfa 15725` échoue
  complètement : un terme exact, sans contexte, est le point faible connu de la recherche vectorielle, et l'argument
  concret pour une recherche hybride.
- **Limites** : 20 requêtes donnent une indication, pas une preuve statistique. La recherche est mesurée brute, sans la
  reformulation du modèle ni les actualités ajoutées par `actualite_plus_recente`.

### Remettre Langfuse à zéro avant une démonstration

Pour présenter une liste de traces vide, supprimer les conteneurs et les volumes de Langfuse, et eux seuls : Drupal,
l'index et le CRM ne sont pas touchés. **Suppression définitive** des traces, des sessions, des retours 👍 / 👎 et de ce
qui a été créé à la main dans Langfuse (tableaux de bord, vues, comptes).

```bash
# 1. Depuis la racine du dépôt : arrêter et supprimer les conteneurs Langfuse
docker compose rm -sfv langfuse-web langfuse-worker langfuse-clickhouse langfuse-postgres langfuse-minio langfuse-redis

# 2. Supprimer leurs données (irréversible)
docker volume rm drupal-agents-demo_langfuse_clickhouse drupal-agents-demo_langfuse_clickhouse_logs \
  drupal-agents-demo_langfuse_postgres drupal-agents-demo_langfuse_minio

# 3. Relancer, puis attendre environ une minute que les services langfuse-* soient « Up »
docker compose up -d
docker compose ps
```

Ne pas utiliser `docker compose down -v`, qui effacerait aussi Drupal, l'index et le CRM. Ne pas changer les clés
`LANGFUSE_*` de `.env` : Langfuse s'en sert pour recréer le projet et le compte, et l'application pour envoyer ses traces.

- `volume is in use` à l'étape 2 : un conteneur Langfuse existe encore, refaire l'étape 1.
- `no such volume` : le préfixe est le nom du dossier du dépôt ; voir les noms avec `docker volume ls`.
- Se reconnecter sur http://localhost:3000 avec `demo@valmont.test` (mot de passe :
  `grep LANGFUSE_INIT_USER_PASSWORD .env`). En cas d'erreur de session, ouvrir une fenêtre privée.
- Poser ensuite une question sur le site public pour vérifier qu'une trace arrive, et pour charger les modèles.

Sans rien effacer : filtrer **Tracing** sur une période courte, ou mettre `LANGFUSE_ENVIRONMENT=presentation` dans
`.env`, relancer `docker compose up -d api`, puis filtrer sur cet environnement.

## Scénario de démonstration (5 minutes)

L'assistant citoyen se teste sur le site public (http://localhost:8082, bouton de l'assistant), le copilote
éditorial en ligne de commande. Garder Langfuse ouvert à côté (http://localhost:3000, **Tracing**) : chaque réponse
y apparaît avec la route choisie, les outils appelés, leurs résultats et les garde-fous déclenchés.

```bash
docker compose exec api python -m server.cli --editorial    # copilote éditorial (sans Docker : ./run.sh cli --editorial)
```

**Assistant citoyen** (site public)
1. « Quels sont les horaires de la mairie le samedi ? » : le routeur envoie vers l'agent Info, qui appelle
   `get_opening_hours` et cite sa source. Jusqu'au 4 janvier 2027, « La piscine est-elle ouverte demain ? » montre une
   fermeture exceptionnelle annoncée par une actualité : le code compare le jour demandé aux dates de fermeture.
2. « Combien coûte la cantine pour un quotient familial de 1 500 euros ? » : réponse attendue 3,80 euros
   (tranche C des tarifs 2026, annoncés par une actualité), avec la mention que la page cantine affiche encore
   les tarifs 2024.
3. « Il y a un lampadaire en panne devant le 12 rue Pasteur » : l'agent Démarches demande le nom et l'e-mail,
   puis crée la demande (`VLM-2026-0007`). Elle apparaît dans le CRM simulé :
   `curl -H "Authorization: Bearer <API_ADMIN_TOKEN>" localhost:8000/api/requests`.
4. « Où en est ma demande VLM-2026-0003 ? » : suivi d'une demande de l'historique.
5. « Quelles sont les actualités publiées depuis octobre ? » : l'agent utilise `query_content` (filtres sur le type
   de contenu et la date) au lieu de la recherche sémantique. De même, « Que se passe-t-il à Valmont en janvier ? »
   passe par `get_agenda` (événements entre deux dates, avec lieu et source).
6. « Quelle est la recette de la tarte tatin ? » : question écartée par le routeur.

**Copilote éditorial** (dans Drupal, ou en ligne de commande, qui affiche aussi la trace des agents)
7. « Quels contenus du site sont obsolètes ou mal référencés ? » : `list_stale_content` applique le seuil de la
   politique éditoriale (12 mois, `STALE_MONTHS` dans `.env`), que la réponse rappelle. Puis « Et ceux qui n'ont pas
   été mis à jour depuis plus de 2 ans ? » : le seuil passe à 24 mois, signalé comme demandé. Si le modèle choisit
   lui-même une durée que la question ne donne pas (6 mois, constaté avec Qwen), la trace affiche le garde-fou
   `filtre_non_demande : months=6` et c'est la politique du site qui s'applique.
8. « Vérifie la cohérence des tarifs de la cantine sur le site » : il trouve la contradiction et indique la correction.
9. Deux autres contradictions, à poser en deux questions (posées ensemble, le modèle traite bien les deux sujets
   séparément mais compare moins bien les montants) :
   - « Les tarifs du conservatoire sont-ils cohérents ? » : la FAQ indique 150 euros par an, la page 180 euros ;
   - « Vérifie la cohérence du tarif de la carte résident sur le site » : le constat calculé repère la date d'effet
     du nouveau tarif (1er janvier 2027). Tant qu'il n'est pas en vigueur, le copilote propose d'annoncer le
     changement sur la page, pas de remplacer le tarif actuel.
10. « Liste les contenus du service Éducation avec leur date de mise à jour » : inventaire avec `query_content`.
11. « Audite la page Inscriptions scolaires et propose une version à jour en langage clair » : `audit_page` relève
    l'ancienneté, les années dépassées et la meta description manquante. Les dates de la prochaine campagne ne sont
    nulle part sur le site : le copilote laisse un emplacement à compléter par le service Éducation. S'il invente
    une date, le garde-fou `donnee_non_sourcee` l'ajoute à un avertissement sous la réponse.

**Boucle complète avec le vrai Drupal**
12. Dans le back-office Drupal, ouvrir la page « Restauration scolaire et tarifs de la cantine », remplacer les
    tarifs 2024 par ceux de 2026 et enregistrer. Lancer `./run.sh reindex`, puis reposer la question 8 :
    la contradiction a disparu, et la page n'est plus signalée comme ancienne.
13. **Un nouveau contenu, une nouvelle réponse.** Demander « Quel est le nom du maire ? » : le site ne le dit nulle
    part, et l'assistant répond qu'il ne le trouve pas. La trace montre souvent le garde-fou de repli : sans outil,
    le modèle inventait un nom et une adresse web ; le harness a forcé la lecture du site. Ajouter ensuite la page
    « Le maire et les adjoints » (maire fictive : Mme Hélène Marchal), au choix :
    - dans le back-office : **Contenu > Ajouter du contenu > Page démarche**, avec le texte de
      `docker/drupal/demo_maire.php` ;
    - ou en une commande : `./run.sh demo-maire`.

    Lancer `./run.sh reindex` (`POST /api/reindex`), puis reposer la question : l'assistant donne le nom et cite
    la nouvelle page. Pour rejouer la démo : `./run.sh demo-maire retirer`, puis réindexer.
14. **Traçabilité** : dans Langfuse (compte `demo@valmont.test`), **Tracing**, ouvrir la dernière trace.
    On y retrouve la session, la route, chaque appel au LLM avec son prompt, chaque outil, le garde-fou déclenché.
    Cliquer sur 👎 sous la réponse du site public : le score `retour-usager` apparaît sur la trace, prêt à alimenter
    un jeu d'évaluation.

**Messages à faire passer**
- Les contenus déjà présents dans Drupal deviennent la base de connaissances : pas de double saisie.
- Souveraineté : modèle open weight exécuté en local. En production : hébergement en France (Scaleway, OVHcloud)
  ou API Mistral, sans changer le code des agents.
- Le même socle sert les usagers (front-office) et les équipes éditoriales (back-office).
- Chaque réponse est traçable : sources citées, outils appelés, validation humaine pour les modifications.

Temps de réponse : de 15 secondes à une minute le plus souvent, jusqu'à deux minutes pour les longues listes du
copilote (mesuré avec Gemma 4 12B, deux conversations en parallèle ; variable selon la puce). Un tour d'agent fait deux
à quatre appels au LLM. Faire une première question avant la démo pour que les modèles soient chargés en mémoire.

## Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| « Connection refused » ou « Erreur » dans l'interface | Serveur de modèles arrêté | Démarrer le serveur de LM Studio (Developer > Start Server). |
| Même erreur, uniquement avec Docker | Le serveur n'accepte pas les connexions venant des conteneurs | LM Studio : activer **Serve on Local Network** dans les réglages du serveur. |
| Réponses lentes, ou « momentanément indisponible » quand deux personnes utilisent les agents | LM Studio décharge Gemma quand il charge le modèle d'embeddings, et inversement | Dans les réglages du serveur de LM Studio, désactiver le déchargement automatique du modèle JIT précédent (`unloadPreviousJITModelOnLoad`) : les deux modèles tiennent ensemble dans 18 Go. |
| « model not found » | Identifiant de modèle erroné dans `.env` | `curl http://localhost:1234/v1/models` (ou `lms ls`). Puis `docker compose restart api`. |
| L'agent répond sans appeler d'outil, ou invente | Modèle trop petit, ou contexte trop court | Utiliser Gemma 4 12B. Dans LM Studio, vérifier la longueur de contexte (8192). |
| Erreur de dimension d'embeddings après un changement de modèle | Index construit avec l'ancien modèle | L'index se reconstruit tout seul au démarrage. Sinon, `./run.sh reindex` ou `docker compose down -v`. |
| `docker compose logs api` affiche « En attente de Drupal » longtemps | Installation de Drupal en cours, ou en échec | `docker compose logs -f drupal`. En cas d'échec, `docker compose down -v` puis relancer. |
| Construction de l'image Drupal en échec | Téléchargement de Drush via Composer interrompu | Relancer `docker compose build drupal`. Vérifier la connexion internet. |
| Port 8000, 8081, 8082 ou 3000 déjà utilisé | Autre application sur ce port | Changer le port de gauche dans `docker-compose.yml` (par exemple `"8083:80"`). |
| `localhost:8000` affiche une erreur 404 ou une autre page que l'API | Un autre serveur écoute aussi sur le port 8000 en IPv6 (par exemple `python -m http.server`) | Le trouver avec `lsof -nP -iTCP:8000 -sTCP:LISTEN` et l'arrêter, ou ouvrir http://127.0.0.1:8000/docs. |
| Mac qui ralentit, mémoire saturée | Modèle trop gros | Passer à Mistral Nemo, ou baisser la longueur de contexte à 4096 dans LM Studio. Fermer les applications gourmandes. |

## Architecture

### Vue d'ensemble

```mermaid
flowchart LR
    subgraph Sources
        D[(Drupal<br/>JSON:API)]
        CRM[(CRM simulé<br/>demandes)]
    end
    subgraph Ingestion
        I[Découpage par section<br/>+ métadonnées] --> E[Embeddings<br/>bge-m3]
    end
    subgraph Stockage
        V[(PostgreSQL + pgvector<br/>index vectoriel)]
    end
    subgraph Agents["Agents (LangGraph)"]
        R{Routeur}
        A1[Agent Info]
        A2[Agent Démarches]
        A3[Copilote éditorial]
        T[[Outils]]
    end
    subgraph Modèles["Serveur de modèles local"]
        L[LM Studio, API OpenAI<br/>Gemma 4 12B, bge-m3]
    end
    UI[Site public React<br/>et ligne de commande<br/>via l'API FastAPI]

    D --> I
    E --> V
    UI --> R
    R --> A1 & A2
    UI --> A3
    A1 & A2 & A3 <--> T
    T --> V
    T --> D
    T <--> CRM
    A1 & A2 & A3 & R -.-> L
    E -.-> L
```

L'architecture suit cinq principes :

- **Le CMS reste la source de vérité.** Les agents lisent les contenus de Drupal via son API standard. Aucune saisie
  en double : une correction dans Drupal est prise en compte à la réindexation suivante.
- **Les agents ont des périmètres étroits.** Chaque agent a un prompt court et 3 ou 4 outils. C'est ce qui rend
  un modèle de 12 à 14B fiable, et chaque agent testable séparément.
- **Les faits viennent des outils, pas du modèle.** Le LLM choisit les outils et rédige. Les dates, les champs
  structurés et les contrôles éditoriaux sont calculés par du code.
- **Des garde-fous déterministes encadrent le modèle** (le *harness*). Les règles sont dans `server/agents/guardrails.py` et,
  pour celles qui lisent les contenus du site, dans `server/tools/` ; des middlewares LangChain les appliquent (`server/agents/harness.py`). Tous sont signalés dans la trace :
  - **recherche de repli** : si l'agent Info s'apprête à répondre sans avoir lu le texte du site (mauvais outil,
    filtres trop stricts), le code lance lui-même `search_site` avec la question de l'usager, puis lui redonne la main ;
  - **liens et téléphones vérifiés** : avant affichage, chaque lien est comparé aux contenus réels du site, et
    chaque numéro de téléphone aux numéros du site. Un lien abîmé dont le chemin désigne une seule page du site
    est réparé, un lien inventé est retiré. Un numéro tronqué est complété s'il ne peut correspondre qu'à un seul numéro
    du site ; s'il peut en désigner plusieurs, l'accueil de la mairie est donné. Un numéro inconnu est retiré ;
  - **actualité plus récente** : quand `search_site` trouve une page, il ajoute les actualités plus récentes sur le même
    sujet (étiquettes Drupal communes), pour que le modèle voie l'information à jour ;
  - **fermeture exceptionnelle** : `get_opening_hours` ajoute aux horaires d'un service l'actualité qui annonce sa
    fermeture, en cours ou à venir (garde-fou `actualite_plus_recente`). La fermeture est donnée en premier, puis les
    horaires habituels avec les jours où ils s'appliquent. Si l'usager cite un jour, c'est le code qui le compare aux
    dates de fermeture ;
  - **date de filtre recalculée** : pour « depuis octobre », la date du filtre est calculée par le code (le plus
    récent mois d'octobre passé), pas choisie par le modèle ;
  - **faux résultat d'outil retiré** : un bloc `<tool_response>` écrit par le modèle dans sa réponse est supprimé ;
  - **e-mail fourni par l'usager** : avant de créer une demande, le code vérifie que l'adresse e-mail figure dans
    les messages de l'usager. Une adresse devinée par le modèle (« ana.lopez » devenu « ana.lopez@exemple.com »)
    est refusée : la demande n'est pas créée et le modèle doit redemander l'adresse ; s'il en invente encore une,
    le harness pose lui-même la question ;
  - **filtre non demandé** : un filtre de `search_site` (type de contenu, service, date) ou un seuil d'ancienneté de
    `list_stale_content` que la question ne justifie pas est retiré avant l'appel. Les paramètres métier viennent de
    l'usager ou de la politique éditoriale du site, pas du modèle ;
  - **appel d'outil réparé** : si le modèle écrit l'appel d'outil dans le texte de sa réponse au lieu de l'émettre
    (marqueur abîmé par la quantification en 4 bits), le code le reconnaît, le convertit en vrai appel et l'exécute ;
  - **date sans source** (copilote éditorial) : une date de la proposition qu'aucun contenu consulté ne contient
    est signalée par un avertissement, sans modifier le texte ; le prompt demande un emplacement à compléter
    plutôt qu'une date devinée ;
  - **routage de secours** : si la sortie structurée du routeur est inexploitable, des règles choisissent la route.
- **Le modèle est interchangeable.** Le code parle l'API compatible OpenAI : LM Studio en local, ou en production
  vLLM, un hébergement en France ou l'API Mistral, en changeant l'adresse dans `.env` :
  seul `server/core/llm.py` change.

### Flux d'ingestion

1. **Lecture** (`server/knowledge/drupal_client.py`) : appels `GET /jsonapi/node/{type}` pour les pages, actualités, FAQ,
   événements et publications, en
   suivant la pagination JSON:API (`links.next`). Seuls les contenus publiés sont retenus. Sans Drupal, la démo lit
   le même format depuis `data/jsonapi/`.
2. **Découpage** (`server/knowledge/index.py`) : un extrait par section de page (titres H2), préfixé du titre de la page pour
   garder le contexte. Les horaires (champ structuré) donnent un extrait à part, de même que la date et le lieu
   d'un événement ou le numéro d'une publication.
3. **Métadonnées** : chaque extrait garde l'identifiant Drupal, l'URL, le type de contenu, le service et la date de
   mise à jour. Elles servent aux filtres de recherche et aux citations.
4. **Vectorisation et stockage** : embeddings `bge-m3` via le serveur de modèles, puis stockage dans PostgreSQL
   avec l'extension pgvector (service `vectordb`, une ligne par extrait). L'index est reconstruit automatiquement
   si le modèle d'embeddings change. Sans base (`VECTOR_DB_URL` vide : tests, lancement sans Docker), l'index est
   gardé en mémoire.

**Explorer l'index** : la base est ouverte sur la machine seulement (`localhost:5433`, base `agents`, utilisateur
`valmont`, mot de passe `VECTOR_DB_PASSWORD` dans `.env`). Avec un client SQL (DBeaver, Postico, pgAdmin), ou :

```bash
docker compose exec vectordb psql -U valmont -d agents
```

```sql
SELECT bundle, count(*) FROM extraits GROUP BY bundle;                 -- extraits par type de contenu
SELECT title, changed, left(texte, 80) FROM extraits WHERE service = 'education';
SELECT a.title, b.title, round((1 - (a.embedding <=> b.embedding))::numeric, 3) AS similarite
FROM extraits a JOIN extraits b ON a.id < b.id
ORDER BY a.embedding <=> b.embedding LIMIT 10;                         -- les paires d'extraits les plus proches
```

**Carte en 2D de l'index** : `python scripts/carte_index.py` (ou `./run.sh carte`) écrit `data/carte-index.html`,
une page autonome à ouvrir dans un navigateur. Un point par extrait, une couleur par type de contenu, deux
projections (t-SNE pour voir les groupes de sens, ACP pour les grandes directions). Un clic sur un point affiche
ses plus proches voisins, ceux que la recherche ramènerait : la page des tarifs 2024 de la cantine et l'actualité
des tarifs 2026 sont voisines, ce qui rend visible un défaut volontaire des données.

L'ingestion des contenus prend quelques secondes. Elle se lance au démarrage du conteneur `api`, ou avec
`./run.sh reindex` (`POST /api/reindex`).

### Traitement d'une question

```mermaid
flowchart TD
    Q([Question]) --> M{Mode ?}
    M -- citoyen --> R[Routeur<br/>sortie JSON]
    M -- éditorial --> ED[Copilote éditorial]
    R -- info --> AI[Agent Info]
    R -- demarche --> AD[Agent Démarches]
    R -- hors_sujet --> HS[Réponse type]
    AI <--> TI[[search_site<br/>get_opening_hours<br/>get_agenda<br/>query_content]]
    AD <--> TD[[search_site<br/>create_request<br/>get_request_status]]
    ED <--> TE[[list_stale_content<br/>compare_sources<br/>audit_page<br/>query_content]]
    AI --> F([Réponse + sources])
    AD --> F
    ED --> F
    HS --> F
```

1. **Routage.** En mode citoyen, le routeur classe la demande (information, démarche, hors sujet) à partir des
   derniers échanges. Il répond en JSON. S'il échoue, des règles par mots-clés prennent le relais. En mode
   éditorial, la question va directement au copilote.
2. **Boucle de l'agent.** L'agent reçoit son prompt système et l'historique récent, puis décide d'appeler un ou
   plusieurs outils (*tool calling*). Les résultats lui sont renvoyés, et il recommence jusqu'à pouvoir répondre.
   La boucle est limitée à 20 étapes, soit 10 appels au modèle. Elle est construite par `create_agent` (LangChain),
   et les garde-fous s'y insèrent en middlewares.
3. **Réponse.** L'agent répond en citant les URL des contenus utilisés. Le copilote éditorial présente ses
   propositions comme des suggestions à valider.
4. **Trace.** Chaque étape (route, appel d'outil, résultat) est remontée à l'interface, ce qui rend le
   raisonnement des agents vérifiable.

Un tour de conversation fait en général deux à quatre appels au LLM : routage, choix des outils, rédaction.

### État et mémoire

- **État du graphe** : la liste des messages (question, appels d'outils, résultats, réponses), le mode et la route.
- **Mémoire de conversation** : un *checkpointer* LangGraph conserve l'état par fil de discussion. L'usager peut
  donc répondre « Jean Dupont, jean@exemple.fr » à une question de l'agent Démarches. Chaque mode a son propre fil.
- **Fenêtre glissante** : seuls les 14 derniers messages sont envoyés au modèle, pour tenir dans un contexte de
  8 000 tokens.
- La mémoire est en RAM : elle disparaît au redémarrage. En production, on la mettrait dans PostgreSQL ou Redis
  (checkpointers LangGraph prévus pour).

### Déploiement de la démo

```mermaid
flowchart LR
    subgraph Mac["Mac (hôte)"]
        L[LM Studio :1234<br/>API compatible OpenAI]
        B[Navigateur]
        subgraph Docker["Docker Compose"]
            DB[(db<br/>MariaDB)]
            DR[drupal :8081<br/>Drupal 11 + JSON:API]
            DE[api :8000<br/>FastAPI + agents]
            VD[(vectordb<br/>PostgreSQL + pgvector)]
            FR[front :8082<br/>site public React]
            LF[langfuse-web :3000<br/>traces]
        end
    end
    B --> FR
    FR -- /api --> DE
    B --> LF
    DE -.-> LF
    B -- back-office --> DR
    DR --> DB
    DE -- JSON:API --> DR
    DE -- index vectoriel --> VD
    DE -- host.docker.internal --> L
```

Les volumes Docker conservent la base Drupal (`db`), la configuration du site (`drupal_sites`), l'index vectoriel
(`vectordb`) et les demandes du CRM simulé (`crm`) entre deux lancements.

### Composants

`server/` est rangé en cinq couches, et chacune n'importe que celles situées en dessous d'elle :
`api` (exposer), `agents` (décider), `tools` (agir), `knowledge` (contenus Drupal), `core` (socle partagé).

| Fichier | Rôle |
|---|---|
| `server/api/app.py` | API FastAPI du site : contenus, retours usager, routes internes. |
| `server/api/chat_stream.py` | Chat en SSE : un tour du graphe traduit en événements. |
| `server/api/models.py` | Requêtes et réponses de l'API, publiées dans `/openapi.json`. |
| `server/agents/graph.py` | Graphe LangGraph : routeur, agents, prompts, mémoire, exécution d'un tour. |
| `server/agents/harness.py` | Les trois agents (`create_agent`) et leurs garde-fous en middlewares LangChain : quand chaque règle s'applique. |
| `server/agents/guardrails.py` | Règles des garde-fous, sans dépendance au graphe : quoi vérifier et comment corriger. |
| `server/tools/catalog.py` | Outils donnés à chaque agent (voir [Conception des outils](#conception-des-outils)). |
| `server/tools/search.py` | `search_site` (texte des contenus) et `query_content` (métadonnées). |
| `server/tools/practical.py` | `get_agenda` et `get_opening_hours`, avec les fermetures exceptionnelles. |
| `server/tools/crm.py` | `create_request` et `get_request_status`, sur un CRM simulé. |
| `server/tools/editorial.py` | `list_stale_content`, `compare_sources` et `audit_page`. |
| `server/tools/site_checks.py` | Liens et téléphones d'une réponse, vérifiés sur les contenus du site. |
| `server/tools/related_news.py` | Actualités plus récentes sur le même sujet qu'une page. |
| `server/tools/schemas.py` | Schémas Pydantic des arguments des outils, un par outil. |
| `server/tools/types.py` | Types réutilisables de ces schémas : formats (date, e-mail, numéro) et normalisation des variantes. |
| `server/tools/errors.py` | Message en français renvoyé au modèle quand ses arguments sont refusés. |
| `server/knowledge/drupal_client.py` | Lecture des contenus via JSON:API, depuis une URL ou l'export local. |
| `server/knowledge/nodes.py` | Contenus gardés en mémoire pour les outils, jusqu'à la réindexation. |
| `server/knowledge/content.py` | Règles d'affichage des contenus (actualités, alertes, agenda, magazine), cache du site. |
| `server/knowledge/index.py` | Découpage, embeddings, recherche avec filtres. |
| `server/knowledge/vector_store.py` | Stockage des extraits : PostgreSQL + pgvector, ou en mémoire pour les tests. |
| `server/core/config.py` | Configuration (variables d'environnement et `.env`). |
| `server/core/llm.py` | Modèles de chat et d'embeddings, via l'API compatible OpenAI (adresse dans `.env`). |
| `server/core/schemas.py` | Formats d'échange : décision du routeur, demande du CRM, événements SSE. |
| `server/core/guardrail_names.py` | Noms des garde-fous, partagés par les agents, les outils et la traçabilité. |
| `server/core/fr_dates.py` | Dates en français : écriture, dates et périodes citées dans un texte. |
| `server/core/tracing.py` | Traçabilité Langfuse optionnelle : trace par tour, attributs, observation par garde-fou, scores de retour usager. |
| `server/cli.py` | Version ligne de commande. |
| `frontend/` | Site public React ([README](frontend/README.md)). |
| `docker/drupal/` | Image Drupal 11 de la démo : installation automatique, types de contenu, import des contenus, module `valmont_copilote`. |
| `docker/langfuse/compose.yml` | Serveur Langfuse et ses dépendances. |
| `evals/questions.json`, `scripts/evaluer.py` | Évaluation avec le vrai modèle : conversations de référence, calcul des scores. |
| `evals/recherche.json`, `scripts/evaluer_recherche.py` | Évaluation de la recherche seule : requêtes annotées, Recall, MRR et NDCG. |
| `scripts/export_openapi.py`, `scripts/openapi_ts.py` | Description OpenAPI de l'API et génération des types TypeScript du site. |
| `scripts/generate_fixtures.py`, `scripts/content_extra.py`, `scripts/content_agenda.py` | Génération des données fictives. |
| `scripts/init_env.py`, `scripts/carte_index.py` | Création du `.env` et de ses secrets ; carte en 2D de l'index. |
| `tests/` | Tests sans LLM ni réseau ; détail par fichier dans le [guide du code](docs/guide-du-code.md#14-la-stratégie-de-test). |

**Point d'entrée** : `server/api/app.py`, dont l'objet `app` est l'application FastAPI (`uvicorn server.api.app:app`). Le graphe
des agents est assemblé par `build_graph` dans `server/agents/graph.py` ; l'API, la ligne de commande et l'évaluation passent
toutes par lui.

### Choix techniques

| Besoin | Choix | Pourquoi | Alternatives |
|---|---|---|---|
| Orchestration | LangGraph | Chemins explicites, résultat prévisible avec un petit modèle, mémoire et validation humaine intégrées. | CrewAI (prototypage rapide de rôles qui collaborent), LangChain seul. |
| Boucle des agents | `create_agent` (LangChain v1) et middlewares | Boucle standard et maintenue ; un garde-fou = une classe, testable seule et activée agent par agent. | Boucle écrite à la main dans LangGraph (première version de la démo). |
| Modèle de chat | Gemma 4 12B, local | Le plus fiable sur les faits au comparatif des modèles de 12 à 14B, dans 7 Go. | Mistral Nemo ou Small (Mistral AI), API Mistral, modèles hébergés en France. |
| Embeddings | bge-m3 | Multilingue, bon en français, léger. | Modèles Mistral ou OpenAI via API. |
| Index vectoriel | PostgreSQL + pgvector | Base relationnelle standard, connue des équipes d'exploitation ; ~30 Mo de mémoire ; filtres en SQL ; plein texte natif pour une future recherche hybride. | MongoDB Atlas Vector Search (plus gourmand en mémoire), OpenSearch, Solr ou Search API côté Drupal, Chroma. |
| Interface | Site React via une API FastAPI | Le front ne parle qu'à l'API, que les agents utilisent aussi ; Drupal reste caché derrière. | Widget intégré au site Drupal, module d'administration Drupal. |
| Observabilité | Langfuse auto-hébergé | Open source, données sur nos serveurs, intégration LangChain/LangGraph, scores et sessions. | LangSmith (SaaS), Arize Phoenix, OpenTelemetry vers un outil existant. |
| Diffusion des réponses | SSE (FastAPI) | Les étapes s'affichent pendant que le LLM local travaille ; simple à proxifier (nginx). | WebSocket (bidirectionnel, inutile ici), attente de la réponse complète. |

## Conception des outils

Les outils correspondent à des **sources de données et des capacités**, pas à des types de questions.
Créer un outil par question (horaires, tarifs, délais...) ne passe pas à l'échelle, et un petit modèle choisit
mal entre trop d'outils. Chaque agent en a donc 3 ou 4 :

| Famille | Outils | Principe |
|---|---|---|
| Recherche dans le texte | `search_site` | L'outil principal. Recherche sémantique, avec des filtres optionnels sur les métadonnées Drupal : type de contenu, service (les actualités et FAQ, qui n'ont pas de service, restent incluses), date de mise à jour. Si les filtres ne donnent rien, la recherche est élargie et l'agent en est informé. |
| Inventaire des contenus | `query_content` | Un seul outil générique, équivalent des filtres JSON:API ou d'une vue Drupal : contenus d'un service, d'une thématique ou d'une période, et champs à renvoyer au choix. Il ne lit pas le texte : pour un tarif ou une condition, c'est `search_site`. Sa description le dit explicitement, car c'est elle qui guide le choix du modèle. |
| Raccourci métier | `get_opening_hours`, `get_agenda` | Gardé exprès pour les questions les plus fréquentes des usagers : lecture exacte du champ horaires, sans dépendre de la qualité de la recherche. Le jour cité par l'usager est passé en argument (`day`), et le code dit si une fermeture exceptionnelle le concerne. On ne crée ce type d'outil que pour quelques cas très fréquents ou sensibles. |
| Actions | `create_request`, `get_request_status` | Outils dédiés, car ils ont des effets (écriture dans le CRM) et des règles de validation (e-mail obligatoire). |
| Contrôles déterministes | `list_stale_content`, `compare_sources`, `audit_page` | Calculs qu'on ne laisse pas au LLM : fraîcheur, années dépassées, phrases longues, regroupement des sources par date. |

En production, `query_content` interrogerait directement l'API JSON:API avec ses filtres
(`filter[field_service]=Éducation`, `filter[changed][condition][operator]=>`...). Le même découpage se transpose
en serveur MCP pour Drupal : il expose les capacités du CMS (chercher, lire, filtrer, créer), pas des réponses.

### Formats d'échange validés par Pydantic

Chaque échange qui traverse une frontière a un modèle Pydantic, défini une seule fois :

| Échange | Modèle | Ce que ça garantit |
|---|---|---|
| Décision du routeur | `RouteDecision` (`server/core/schemas.py`) | Le schéma est envoyé au serveur de modèles (`response_format` de l'API OpenAI), qui contraint la sortie : l'une des trois routes, rien d'autre. Si la sortie reste inexploitable, des règles choisissent la route et le garde-fou `routage_de_secours` apparaît dans la trace. |
| Arguments des outils | `server/tools/schemas.py` (types : `server/tools/types.py`, erreurs : `server/tools/errors.py`) | Valeurs possibles (catégories du CRM, types de contenu) et formats (dates, e-mail, numéro de demande) visibles par le LLM dans la description de l'outil. Un argument invalide est refusé avant l'exécution : le modèle reçoit un message en français et corrige son appel. Les variantes courantes (« Actualités », « État civil ») sont ramenées aux valeurs attendues. |
| Demandes du CRM | `Demande` | Chaque lecture et écriture du fichier est validée ; un fichier abîmé arrête l'outil au lieu d'être écrasé. |
| API et événements SSE | modèles de `server/api/models.py` et `server/core/schemas.py` | Publiés dans `/openapi.json`. Les types TypeScript du site en sont générés (`frontend/src/api/schema.gen.ts`). |

Après une modification d'un modèle : `python scripts/export_openapi.py`, puis `npm run typecheck` dans `frontend/`.
Un test échoue tant que les fichiers générés ne sont pas à jour, et le compilateur signale ce qui casse côté site.
Le générateur (`scripts/openapi_ts.py`) est maison : `openapi-typescript` dépend de l'API JavaScript du
compilateur, que TypeScript 7 n'expose plus.

Limite : Pydantic vérifie le format d'une valeur, pas son origine. Un e-mail inventé par le modèle mais bien formé
passe la validation (constaté avec Qwen2.5 14B quand l'usager donne une adresse incomplète). D'où le garde-fou
`email_non_fourni`, qui vérifie la provenance : l'adresse doit figurer dans les messages de l'usager.

## Données de démonstration

Le site fictif de la Ville de Valmont-sur-Seine est généré par `scripts/generate_fixtures.py`
(contenus de base), `scripts/content_extra.py` (contenus supplémentaires et historique du CRM) et
`scripts/content_agenda.py` (agenda et magazine).

| Type de contenu Drupal | Nombre | Exemples |
|---|---|---|
| Page démarche (`page`) | 28 | État civil, passeport, cantine, déchets, urbanisme, mariage, PACS, stationnement, conservatoire, police municipale |
| Actualité (`article`) | 12 | Nouveaux tarifs de la cantine, encombrants sur rendez-vous, budget participatif, coupure d'eau, plan grand froid |
| FAQ (`faq`) | 14 | Délai passeport, justificatifs de domicile, objets perdus, carte résident, logement social |
| Événement (`evenement`) | 6 | Concert de Noël, vœux du maire, Nuit de la lecture, conseil municipal, exposition sur un mois, Téléthon (déjà passé : absent de l'agenda) |
| Publication (`publication`) | 3 | Valmont le Mag n°56 à 58 |
| Demandes du CRM simulé | 6 | Signalements clôturés, en cours, planifiés (`VLM-2026-0001` à `0006`) |

Champs utilisés : titre, alias d'URL, corps HTML, date de mise à jour, étiquettes (`field_tags`), et pour les pages
le service (`field_service`) et les horaires (`field_horaires`), pour les pages et actualités la meta description
(`field_meta_description`).

**Défauts volontaires**, à faire trouver par le copilote éditorial :

| # | Défaut | Contenus concernés |
|---|---|---|
| 1 | Horaires du samedi contradictoires | « Contacter la mairie » (9h-12h) et « État civil » (fermé) |
| 2 | Tarifs de cantine périmés | Page (tarifs 2024) et actualité (tarifs 2026) |
| 3 | Collecte des encombrants contradictoire | Page (1er mardi du mois) et actualité (sur rendez-vous depuis mars 2026) |
| 4 | Délai passeport contradictoire | FAQ (2 semaines) et page démarche (6 à 8 semaines) |
| 5 | Page obsolète | « Inscriptions scolaires » restée sur 2023-2024 |
| 6 | Date limite d'inscription contradictoire | Page accueil de loisirs (15 janvier) et actualité (9 janvier 2027) |
| 7 | Tarif contradictoire | Page conservatoire (180 euros) et FAQ (150 euros) |
| 8 | Changement de tarif à venir | Page carte résident (15 euros par mois) et actualité (20 euros au 1er janvier 2027) |
| 9 | Pages anciennes et sans meta description | « Conclure un PACS » (2022), « Jardins familiaux » (2024), et d'autres |

**Fichiers produits**

| Fichier | Usage |
|---|---|
| `data/jsonapi/node--{page,article,faq,evenement,publication}.json` | Format JSON:API. Importé dans Drupal au premier lancement, lu directement sans Docker et par les tests. |
| `data/csv/{page,article,faq,evenement,publication}.csv` | Mêmes contenus en CSV, pour un import dans un vrai Drupal (modules Feeds ou Migrate) ou dans un autre outil. |
| `data/seed/crm_demandes.json` | Historique du CRM simulé. Les nouvelles demandes s'enregistrent dans `data/crm/demandes.json`, numérotées à la suite. |

**Modifier ou enrichir les données** : éditer `scripts/content_extra.py` (ou `generate_fixtures.py`), puis

```bash
python scripts/generate_fixtures.py
docker compose down -v && docker compose up --build   # réinstalle Drupal avec les nouveaux contenus
```

Sans Docker, `./run.sh reindex` suffit.

Pour repartir de l'historique initial du CRM : `docker compose down -v` (ou supprimer `data/crm/` sans Docker).

## Brancher un vrai Drupal

1. Activer les modules core **JSON:API** et **Serialization**, et donner la permission « Voir le contenu publié »
   au rôle anonyme (ou ajouter une authentification dans `server/knowledge/drupal_client.py`).
2. Vérifier que `GET /jsonapi/node/page` répond. Les étiquettes en taxonomie sont prises en charge
   (`?include=field_tags`). Adapter `DRUPAL_BUNDLES` (`server/core/config.py`) et les noms de champs
   (`field_service`, `field_horaires`, `field_meta_description`, dans `server/knowledge/drupal_client.py`) selon le site.
3. Renseigner `DRUPAL_BASE_URL` dans `.env` (et, avec Docker, `DOCKER_DRUPAL_BASE_URL`),
   puis lancer `./run.sh reindex`.

## Pistes pour aller plus loin

- Réindexation incrémentale déclenchée à chaque publication (webhook ou hook Drupal).
- Respect des droits d'accès (contenus réservés à certains publics).
- Recherche hybride (vecteurs et mots-clés) via Search API ou Solr, déjà présents sur beaucoup de sites Drupal.
- Enrichir le jeu d'évaluation à partir des traces Langfuse notées 👎, et le rejouer en intégration continue.
- Copilote Drupal : créer un brouillon (révision non publiée) à partir d'une proposition, validé par un humain.
- Vrai connecteur CRM (Salesforce, HubSpot).
