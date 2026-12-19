<?php

/**
 * @file
 * Importe les contenus fictifs (fichiers JSON:API de data/jsonapi, montés dans /opt/setup/jsonapi).
 *
 * Conserve les UUID, les alias d'URL et les dates de mise à jour d'origine, pour que l'audit de fraîcheur
 * du copilote éditorial fonctionne. Les étiquettes deviennent des termes de la taxonomie « tags ».
 *
 * Exécution : drush php:script import.php (idempotent : un contenu déjà importé est ignoré).
 */

use Drupal\node\Entity\Node;
use Drupal\taxonomy\Entity\Term;

$dir = getenv('DEMO_JSONAPI_DIR') ?: '/opt/setup/jsonapi';
$term_storage = \Drupal::entityTypeManager()->getStorage('taxonomy_term');
$node_storage = \Drupal::entityTypeManager()->getStorage('node');

/**
 * Retourne l'identifiant du terme « tags » portant ce nom, en le créant si besoin.
 */
$term_id = function (string $name) use ($term_storage): int {
  $existing = $term_storage->loadByProperties(['vid' => 'tags', 'name' => $name]);
  if ($existing) {
    return (int) reset($existing)->id();
  }
  $term = Term::create(['vid' => 'tags', 'name' => $name]);
  $term->save();
  return (int) $term->id();
};

$created = 0;
$skipped = 0;
foreach (['page', 'article', 'faq', 'evenement', 'publication'] as $bundle) {
  $file = "$dir/node--$bundle.json";
  if (!is_readable($file)) {
    echo "Fichier absent : $file\n";
    continue;
  }
  $doc = json_decode(file_get_contents($file), TRUE, 512, JSON_THROW_ON_ERROR);
  foreach ($doc['data'] as $item) {
    $a = $item['attributes'];
    if ($node_storage->loadByProperties(['uuid' => $item['id']])) {
      $skipped++;
      continue;
    }
    $timestamp = strtotime($a['changed']);
    $values = [
      'type' => $bundle,
      'uuid' => $item['id'],
      'title' => $a['title'],
      'status' => !empty($a['status']),
      'uid' => 1,
      'created' => strtotime($a['created'] ?? $a['changed']),
      // Une date explicite est conservée à la création du contenu.
      'changed' => $timestamp,
      'body' => ['value' => $a['body']['value'] ?? '', 'format' => 'basic_html'],
      'path' => ['alias' => $a['path']['alias'] ?? NULL],
    ];
    $node = Node::create($values);
    if ($node->hasField('field_tags')) {
      $node->set('field_tags', array_map(
        fn($name) => ['target_id' => $term_id($name)],
        $a['field_tags'] ?? []
      ));
    }
    $simple_fields = [
      'field_service', 'field_horaires', 'field_meta_description',
      'field_date_debut', 'field_date_fin', 'field_lieu', 'field_categorie',
      'field_numero', 'field_periode', 'field_date_parution',
    ];
    foreach ($simple_fields as $field) {
      if ($node->hasField($field) && isset($a[$field]) && $a[$field] !== '') {
        $node->set($field, $a[$field]);
      }
    }
    $node->save();
    $created++;
  }
}

echo "Import terminé : $created contenus créés, $skipped déjà présents.\n";
