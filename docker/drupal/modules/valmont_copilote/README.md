# Copilote éditorial (`valmont_copilote`)

Module Drupal qui met le copilote éditorial dans le back-office : contenus à revoir, audit d'une page et chat.
Il est en **lecture seule** : aucune de ses routes n'écrit dans les contenus.

Le module n'est qu'une interface. Les agents, leurs outils et leurs garde-fous sont dans l'API Python de ce dépôt
(`server/`), sans laquelle seule la liste des contenus à revoir fonctionne.

- [Prérequis](#prérequis)
- [Utilisation](#utilisation)
- [Installation](#installation)
- [Configuration](#configuration)
- [Droits d'accès et sécurité](#droits-daccès-et-sécurité)
- [Dépannage](#dépannage)
- [Développement](#développement)
- [Désinstallation](#désinstallation)

## Prérequis

- Drupal 11.1 ou plus récent (testé avec Drupal 11.5 et PHP 8.5), module core `node` ;
- l'API des agents démarrée, joignable depuis le serveur Drupal, avec un jeton `API_ADMIN_TOKEN` ;
- cette API doit lire les contenus **du même site Drupal** : voir
  [Brancher un vrai Drupal](../../../../README.md#brancher-un-vrai-drupal).

## Utilisation

| Écran | Accès | Contenu |
|---|---|---|
| Tableau de bord | **Contenu > Copilote éditorial** (`/admin/content/copilote`) | Chat, et liste des contenus anciens ou sans meta description, calculée par Drupal sans IA |
| Panneau latéral | **Modifier un contenu > Auditer cette page** | L'audit s'ouvre à côté du formulaire, sans perdre les modifications en cours |
| Onglet du contenu | Onglet **Copilote** (`/node/{id}/copilote`) | Le même audit, en pleine page |

Les boutons du panneau :

- **Auditer cette page** : analyse la page seule et propose une version à jour en langage clair ;
- **Vérifier la cohérence avec le site** : compare la page aux autres contenus, par exemple pour trouver deux tarifs
  différents ;
- **Relire le site** : fait relire les contenus par l'API. À utiliser après avoir enregistré une correction, sinon le
  copilote répond avec l'ancienne version.

À savoir :

- le copilote lit la version **publiée et enregistrée**, pas les modifications en cours ni les brouillons ;
- une réponse prend environ une minute avec un modèle local ;
- ses propositions sont à relire avant d'être utilisées : le modèle peut se tromper.

## Installation

### Dans la démo

Rien à faire : le module est copié dans l'image et activé à chaque démarrage du conteneur. Pour l'ajouter à une démo
déjà installée, ou prendre en compte une modification du code, sans toucher aux contenus :

```bash
docker compose up -d --build drupal
```

### Sur un autre site Drupal

1. Copier le dossier `valmont_copilote` dans `web/modules/custom/`.
2. Renseigner l'adresse de l'API et le jeton (voir [Configuration](#configuration)).
3. Activer le module :

   ```bash
   drush pm:install valmont_copilote -y
   drush cache:rebuild
   ```

4. Vérifier les droits. Le rôle `content_editor`, s'il existe, reçoit la permission à l'installation. Pour un autre
   rôle :

   ```bash
   drush role:perm:add mon_role 'use valmont copilote'
   ```

5. Si les types de contenu diffèrent de ceux de la démo, adapter la constante `BUNDLES` de `src/ContentReview.php`,
   comme `DRUPAL_BUNDLES` dans `server/core/config.py`. La liste cherche la meta description dans le champ
   `field_meta_description`.

Les réponses arrivent au fil de l'eau (SSE) : un proxy placé devant Drupal ne doit pas les mettre en tampon, et son
délai d'attente doit dépasser la durée d'une réponse. Le module envoie déjà l'en-tête `X-Accel-Buffering: no`, reconnu
par nginx.

## Configuration

| Réglage | `settings.php` | Variable d'environnement | Par défaut |
|---|---|---|---|
| Adresse de l'API | `valmont_copilote.api_url` | `COPILOTE_API_URL` | `http://api:8000` |
| Jeton de l'API (obligatoire) | `valmont_copilote.api_token` | `API_ADMIN_TOKEN` | aucun |
| Ancienneté d'un contenu à revoir, en mois | non | `STALE_MONTHS` | `12` |
| Date du jour simulée, pour une démo (`AAAA-MM-JJ`) | non | `TODAY` | date réelle |

`settings.php` l'emporte sur les variables d'environnement. Exemple :

```php
$settings['valmont_copilote.api_url'] = 'https://agents.example.org';
$settings['valmont_copilote.api_token'] = getenv('MON_JETON_API');
```

Le jeton doit être le même que `API_ADMIN_TOKEN` côté API, et ne doit pas être commité. `STALE_MONTHS` et `TODAY`
doivent aussi être identiques des deux côtés, pour que la liste et le chat donnent les mêmes résultats. Dans la démo,
tout vient du fichier `.env` à la racine du dépôt.

## Droits d'accès et sécurité

- Toutes les routes demandent la permission **Utiliser le copilote éditorial** (`use valmont copilote`), qui ne donne
  aucun droit d'écriture. L'audit demande en plus le droit de voir le contenu.
- Le navigateur ne parle qu'à Drupal, qui relaie vers l'API : le jeton de l'API reste côté serveur.
- Les deux routes POST (chat et « Relire le site ») exigent un jeton CSRF.
- Le mode éditorial est imposé par Drupal, le navigateur ne le choisit pas.
- Les réponses du modèle ne sont jamais converties en HTML : une balise dans une réponse s'affiche comme du texte.

## Dépannage

| Message ou symptôme | Cause | Solution |
|---|---|---|
| « Copilote non configuré : jeton API_ADMIN_TOKEN absent. » | Drupal n'a pas de jeton | Le renseigner. Dans la démo : `.env`, puis `docker compose up -d` |
| « L'API refuse le jeton de Drupal » | Jeton différent ou absent côté API | Utiliser la même valeur des deux côtés, puis redémarrer l'API |
| « Le copilote ne répond pas. » | API arrêtée, ou adresse fausse | Démarrer l'API, vérifier `COPILOTE_API_URL` |
| « Le copilote est déjà très sollicité. » | Trop de demandes en même temps | Réessayer dans une minute |
| « Ce contenu n'est pas publié » | Le copilote ne lit que les contenus publiés | Publier le contenu avant l'audit |
| Une correction n'est pas prise en compte | L'API utilise encore l'ancienne version | Enregistrer, puis **Relire le site** |
| Pas de bouton « Auditer cette page » | Permission absente, ou contenu pas encore créé | Donner la permission, enregistrer le contenu une première fois |

Les erreurs de l'API sont aussi écrites dans le journal de Drupal (`drush watchdog:show`). Pour les problèmes du modèle
lui-même, voir le [dépannage général](../../../../README.md#dépannage).

## Développement

| Fichier | Rôle |
|---|---|
| `src/CopiloteClient.php` | Appels à l'API, avec le jeton |
| `src/Controller/CopiloteController.php` | Tableau de bord, audit, relais du flux SSE |
| `src/ContentReview.php` | Contenus à revoir, avec les règles de l'outil `list_stale_content` des agents |
| `src/Hook/CopiloteHooks.php` | Bouton du formulaire d'édition |
| `js/format.js`, `js/panel.js`, `css/panel.css` | Lecture du flux et du Markdown, panneau, styles |

Tests, depuis la racine du dépôt :

```bash
node --test docker/drupal/tests/*.mjs
```

Le parcours d'une question côté API est décrit dans le [guide du code](../../../../docs/guide-du-code.md).

## Désinstallation

```bash
drush pm:uninstall valmont_copilote -y
```

Le module n'a ni table ni configuration propre, et les contenus ne changent pas. Dans la démo, le conteneur le réactive
à chaque démarrage : retirer aussi l'étape correspondante de `docker/drupal/entrypoint.sh`.
