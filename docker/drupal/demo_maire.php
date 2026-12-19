<?php

/**
 * @file
 * Démonstration « nouveau contenu » : ajoute (ou retire) la page « Le maire et les adjoints ».
 *
 * Au départ, le site ne donne nulle part le nom du maire : à « Quel est le nom du maire ? », l'assistant
 * répond honnêtement qu'il ne le trouve pas. Après l'ajout de cette page et une réindexation, il répond
 * avec le nom et cite la page. Le maire et ses adjoints sont fictifs.
 *
 * Exécution dans le conteneur Drupal :
 *   drush php:script demo_maire.php              ajoute la page (sans effet si elle existe déjà)
 *   drush php:script demo_maire.php -- retirer   la supprime, pour rejouer la démo
 * Raccourcis depuis l'hôte : ./run.sh demo-maire et ./run.sh demo-maire-retirer
 */

use Drupal\node\Entity\Node;
use Drupal\taxonomy\Entity\Term;

const DEMO_MAIRE_UUID = '6d0f6a52-6f4e-4b0e-9a54-0c8f2a5d7e01';

$node_storage = \Drupal::entityTypeManager()->getStorage('node');
$existing = $node_storage->loadByProperties(['uuid' => DEMO_MAIRE_UUID]);
$remove = in_array('retirer', $extra ?? [], TRUE);

if ($remove) {
  foreach ($existing as $node) {
    $node->delete();
  }
  echo $existing ? "Page « Le maire et les adjoints » supprimée.\n" : "Page déjà absente.\n";
  return;
}
if ($existing) {
  echo "Page « Le maire et les adjoints » déjà présente.\n";
  return;
}

$term_ids = [];
foreach (['maire', 'élus', 'conseil municipal'] as $name) {
  $terms = \Drupal::entityTypeManager()->getStorage('taxonomy_term')->loadByProperties(['vid' => 'tags', 'name' => $name]);
  $term = $terms ? reset($terms) : Term::create(['vid' => 'tags', 'name' => $name]);
  $term->save();
  $term_ids[] = ['target_id' => $term->id()];
}

$node = Node::create([
  'type' => 'page',
  'uuid' => DEMO_MAIRE_UUID,
  'title' => 'Le maire et les adjoints',
  'status' => 1,
  'uid' => 1,
  'path' => ['alias' => '/vie-municipale/le-maire'],
  'field_service' => 'Vie municipale',
  'field_horaires' => 'Permanences du maire : le samedi de 10h à 12h, sur rendez-vous.',
  'field_meta_description' => 'Le maire de Valmont-sur-Seine, ses adjoints et leurs délégations.',
  'field_tags' => $term_ids,
  'body' => [
    'format' => 'basic_html',
    'value' => '<p>Le maire de Valmont-sur-Seine est Mme Hélène Marchal, élue en mars 2026. Elle préside le conseil municipal, composé de 33 élus.</p>
<h2>Les adjoints au maire</h2><p>M. Karim Haddad, premier adjoint, chargé des finances et de l\'urbanisme. Mme Sophie Lemaire, chargée de l\'éducation et de la petite enfance. M. Julien Perrot, chargé de la culture, du sport et de la vie associative. Mme Nadia Benkacem, chargée des solidarités et des seniors.</p>
<h2>Rencontrer le maire</h2><p>Le maire reçoit les habitants lors de permanences le samedi de 10h à 12h, à l\'hôtel de ville, sur rendez-vous pris auprès du cabinet du maire au 01 30 00 00 01.</p>',
  ],
]);
$node->save();
echo "Page « Le maire et les adjoints » créée : /vie-municipale/le-maire (nœud " . $node->id() . ").\n";
