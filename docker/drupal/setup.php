<?php

/**
 * @file
 * Crée les types de contenu et les champs de la démo sur un Drupal installé avec le profil « standard ».
 *
 * - page    (« Page démarche ») : corps, service, horaires, meta description, étiquettes
 * - article (« Actualité »)     : corps, meta description, étiquettes (champ taxonomie du profil standard)
 * - faq     (« FAQ »)           : corps, étiquettes
 * - evenement   (« Événement »)   : description, date de début, date de fin, lieu, catégorie, meta description, étiquettes
 * - publication (« Publication ») : sommaire, numéro, période, date de parution, meta description, étiquettes
 *
 * Exécution : drush php:script setup.php (idempotent).
 */

use Drupal\field\Entity\FieldConfig;
use Drupal\field\Entity\FieldStorageConfig;
use Drupal\filter\Entity\FilterFormat;
use Drupal\node\Entity\NodeType;
use Drupal\taxonomy\Entity\Vocabulary;

// 1. Types de contenu (page et article existent déjà dans le profil standard : on les renomme).
$types = [
  'page' => ['Page démarche', 'Démarches et services municipaux.'],
  'article' => ['Actualité', 'Actualités de la ville.'],
  'faq' => ['FAQ', 'Questions fréquentes des usagers.'],
  'evenement' => ['Événement', "Rendez-vous de l'agenda de la ville."],
  'publication' => ['Publication', 'Numéros du magazine municipal.'],
];
foreach ($types as $id => [$label, $description]) {
  $type = NodeType::load($id) ?? NodeType::create(['type' => $id]);
  $type->set('name', $label);
  $type->set('description', $description);
  $type->save();
}

// 2. Prérequis que le profil standard fournissait jusqu'ici, mais plus forcément selon la version de Drupal 11
// (configuration déplacée dans des « recipes ») : on les crée s'ils manquent.
$module_list = \Drupal::service('extension.list.module');
foreach (['text_with_summary', 'taxonomy', 'path', 'datetime'] as $module) {
  if ($module_list->exists($module) && !\Drupal::moduleHandler()->moduleExists($module)) {
    \Drupal::service('module_installer')->install([$module]);
  }
}
if (!Vocabulary::load('tags')) {
  Vocabulary::create(['vid' => 'tags', 'name' => 'Tags'])->save();
}
if (!FilterFormat::load('basic_html')) {
  FilterFormat::create(['format' => 'basic_html', 'name' => 'Basic HTML', 'weight' => 0])->save();
}
if (!FieldStorageConfig::loadByName('node', 'body')) {
  FieldStorageConfig::create([
    'field_name' => 'body',
    'entity_type' => 'node',
    'type' => 'text_with_summary',
    'persist_with_no_fields' => TRUE,
  ])->save();
}
if (!FieldStorageConfig::loadByName('node', 'field_tags')) {
  FieldStorageConfig::create([
    'field_name' => 'field_tags',
    'entity_type' => 'node',
    'type' => 'entity_reference',
    'cardinality' => -1,
    'settings' => ['target_type' => 'taxonomy_term'],
  ])->save();
}

// 3. Stockages de champs propres à la démo.
$storages = [
  'field_service' => ['type' => 'string', 'cardinality' => 1, 'settings' => ['max_length' => 128]],
  'field_horaires' => ['type' => 'string_long', 'cardinality' => 1, 'settings' => []],
  'field_meta_description' => ['type' => 'string', 'cardinality' => 1, 'settings' => ['max_length' => 255]],
  // Dates « date seule » : JSON:API les expose au format AAAA-MM-JJ.
  'field_date_debut' => ['type' => 'datetime', 'cardinality' => 1, 'settings' => ['datetime_type' => 'date']],
  'field_date_fin' => ['type' => 'datetime', 'cardinality' => 1, 'settings' => ['datetime_type' => 'date']],
  'field_lieu' => ['type' => 'string', 'cardinality' => 1, 'settings' => ['max_length' => 128]],
  'field_categorie' => ['type' => 'string', 'cardinality' => 1, 'settings' => ['max_length' => 64]],
  'field_numero' => ['type' => 'integer', 'cardinality' => 1, 'settings' => ['unsigned' => TRUE]],
  'field_periode' => ['type' => 'string', 'cardinality' => 1, 'settings' => ['max_length' => 64]],
  'field_date_parution' => ['type' => 'datetime', 'cardinality' => 1, 'settings' => ['datetime_type' => 'date']],
];
foreach ($storages as $name => $def) {
  if (!FieldStorageConfig::loadByName('node', $name)) {
    FieldStorageConfig::create([
      'field_name' => $name,
      'entity_type' => 'node',
      'type' => $def['type'],
      'cardinality' => $def['cardinality'],
      'settings' => $def['settings'],
    ])->save();
  }
}

// 4. Rattachement des champs aux types de contenu.
// body et field_tags (taxonomie « tags ») : stockages garantis à l'étape 2.
$tags_settings = [
  'handler' => 'default:taxonomy_term',
  'handler_settings' => ['target_bundles' => ['tags' => 'tags'], 'auto_create' => TRUE],
];
$fields = [
  'page' => [
    'body' => ['Corps', ['display_summary' => TRUE]],
    'field_service' => ['Service', []],
    'field_horaires' => ['Horaires', []],
    'field_meta_description' => ['Meta description', []],
    'field_tags' => ['Étiquettes', $tags_settings],
  ],
  'article' => [
    'body' => ['Corps', ['display_summary' => TRUE]],
    'field_meta_description' => ['Meta description', []],
    'field_tags' => ['Étiquettes', $tags_settings],
  ],
  'faq' => [
    'body' => ['Réponse', ['display_summary' => FALSE]],
    'field_tags' => ['Étiquettes', $tags_settings],
  ],
  'evenement' => [
    'field_date_debut' => ['Date de début', []],
    'field_date_fin' => ['Date de fin', []],
    'field_lieu' => ['Lieu', []],
    'field_categorie' => ['Catégorie', []],
    'body' => ['Description', ['display_summary' => TRUE]],
    'field_meta_description' => ['Meta description', []],
    'field_tags' => ['Étiquettes', $tags_settings],
  ],
  'publication' => [
    'field_numero' => ['Numéro', ['min' => 1]],
    'field_periode' => ['Période couverte', []],
    'field_date_parution' => ['Date de parution', []],
    'body' => ['Sommaire', ['display_summary' => TRUE]],
    'field_meta_description' => ['Meta description', []],
    'field_tags' => ['Étiquettes', $tags_settings],
  ],
];
// Champs obligatoires dans le formulaire d'édition (le front et les agents en ont besoin).
$required = [
  'evenement' => ['field_date_debut', 'field_lieu'],
  'publication' => ['field_numero', 'field_date_parution'],
];
foreach ($fields as $bundle => $bundle_fields) {
  foreach ($bundle_fields as $name => [$label, $settings]) {
    $field = FieldConfig::loadByName('node', $bundle, $name);
    if (!$field) {
      $storage = FieldStorageConfig::loadByName('node', $name);
      if (!$storage) {
        throw new \RuntimeException("Stockage de champ introuvable : node.$name");
      }
      $field = FieldConfig::create([
        'field_storage' => $storage,
        'bundle' => $bundle,
        'label' => $label,
        'settings' => $settings,
      ]);
    }
    else {
      $field->setLabel($label);
    }
    $field->setRequired(in_array($name, $required[$bundle] ?? [], TRUE));
    $field->save();
  }
}

// 5. Affichage des champs dans le formulaire d'édition et sur la page publique.
$widgets = [
  'body' => 'text_textarea_with_summary',
  'field_service' => 'string_textfield',
  'field_horaires' => 'string_textarea',
  'field_meta_description' => 'string_textfield',
  'field_tags' => 'entity_reference_autocomplete_tags',
  'field_date_debut' => 'datetime_default',
  'field_date_fin' => 'datetime_default',
  'field_lieu' => 'string_textfield',
  'field_categorie' => 'string_textfield',
  'field_numero' => 'number',
  'field_periode' => 'string_textfield',
  'field_date_parution' => 'datetime_default',
];
$formatters = [
  'body' => ['type' => 'text_default', 'label' => 'hidden'],
  'field_service' => ['type' => 'string', 'label' => 'inline'],
  'field_horaires' => ['type' => 'basic_string', 'label' => 'above'],
  'field_tags' => ['type' => 'entity_reference_label', 'label' => 'inline'],
  'field_date_debut' => ['type' => 'datetime_custom', 'label' => 'inline', 'settings' => ['date_format' => 'l j F Y']],
  'field_date_fin' => ['type' => 'datetime_custom', 'label' => 'inline', 'settings' => ['date_format' => 'l j F Y']],
  'field_lieu' => ['type' => 'string', 'label' => 'inline'],
  'field_categorie' => ['type' => 'string', 'label' => 'inline'],
  'field_numero' => ['type' => 'number_integer', 'label' => 'inline'],
  'field_periode' => ['type' => 'string', 'label' => 'inline'],
  'field_date_parution' => ['type' => 'datetime_custom', 'label' => 'inline', 'settings' => ['date_format' => 'j F Y']],
];
/** @var \Drupal\Core\Entity\EntityDisplayRepositoryInterface $displays */
$displays = \Drupal::service('entity_display.repository');
foreach ($fields as $bundle => $bundle_fields) {
  $form = $displays->getFormDisplay('node', $bundle, 'default');
  $view = $displays->getViewDisplay('node', $bundle, 'default');
  $weight = 0;
  foreach (array_keys($bundle_fields) as $name) {
    $form->setComponent($name, ['type' => $widgets[$name], 'weight' => $weight]);
    if (isset($formatters[$name])) {
      $view->setComponent($name, $formatters[$name] + ['weight' => $weight]);
    }
    else {
      // La meta description sert au référencement : elle n'est pas affichée dans la page.
      $view->removeComponent($name);
    }
    $weight++;
  }
  $form->setComponent('path', ['type' => 'path', 'weight' => 30]);
  $form->save();
  $view->save();
}

// 6. Lecture anonyme des contenus (nécessaire à l'API JSON:API sans authentification).
user_role_grant_permissions('anonymous', ['access content']);

echo "Types de contenu et champs prêts.\n";
