#!/bin/bash
# Premier démarrage : installe Drupal, crée les types de contenu de la démo et importe les contenus fictifs.
# Si une étape a échoué lors d'un démarrage précédent, elle est reprise (les scripts sont idempotents).
# Démarrages suivants : rien à faire (base et settings.php conservés dans des volumes).
set -euo pipefail
cd /opt/drupal

DB_HOST="${DRUPAL_DB_HOST:-db}"
DB_NAME="${DRUPAL_DB_NAME:-drupal}"
DB_USER="${DRUPAL_DB_USER:-drupal}"
DB_PASS="${DRUPAL_DB_PASSWORD:-drupal}"
ADMIN_PASS="${DRUPAL_ADMIN_PASSWORD:-admin}"
# Le suffixe de version force une nouvelle configuration (scripts idempotents) quand la démo ajoute des types de contenu :
# v2 = types « evenement » et « publication ».
READY_MARKER="web/sites/default/files/.demo-ready-v2"

echo "[demo] Attente de la base de données ${DB_HOST}..."
until php -r "new PDO('mysql:host=${DB_HOST};dbname=${DB_NAME}', '${DB_USER}', '${DB_PASS}');" 2>/dev/null; do
  sleep 2
done

if drush status --field=bootstrap 2>/dev/null | grep -q "Successful"; then
  echo "[demo] Drupal déjà installé."
else
  echo "[demo] Installation de Drupal (1 à 3 minutes)..."
  rm -f "$READY_MARKER"
  drush site:install standard -y \
    --db-url="mysql://${DB_USER}:${DB_PASS}@${DB_HOST}:3306/${DB_NAME}" \
    --site-name="Ville de Valmont-sur-Seine" \
    --site-mail="contact@valmont-sur-seine.fr" \
    --account-name=admin --account-pass="${ADMIN_PASS}" --account-mail="admin@valmont-sur-seine.fr"
fi

if [ -f "$READY_MARKER" ]; then
  echo "[demo] Site de démonstration déjà configuré."
else
  echo "[demo] Configuration du site de démonstration..."
  drush pm:install jsonapi serialization -y
  drush config:set system.date timezone.default Europe/Paris -y
  echo "[demo] Création des types de contenu et des champs..."
  drush php:script /opt/setup/setup.php
  echo "[demo] Import des contenus fictifs..."
  drush php:script /opt/setup/import.php
  drush cache:rebuild
  mkdir -p web/sites/default/files
  touch "$READY_MARKER"
  chown -R www-data:www-data web/sites/default/files
  echo "[demo] Drupal prêt : http://localhost:8081 (admin / ${ADMIN_PASS})"
fi

# Copilote éditorial : à chaque démarrage, pour l'ajouter aussi à un Drupal déjà installé et relire son code après une
# nouvelle version de l'image. Un échec ici n'empêche pas le site de démarrer.
if drush pm:install valmont_copilote -y && drush cache:rebuild; then
  echo "[demo] Copilote éditorial : http://localhost:8081/admin/content/copilote"
else
  echo "[demo] Copilote éditorial non activé (voir les messages ci-dessus)."
fi
chown -R www-data:www-data web/sites/default/files

exec apache2-foreground
