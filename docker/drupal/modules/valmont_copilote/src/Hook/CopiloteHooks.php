<?php

declare(strict_types=1);

namespace Drupal\valmont_copilote\Hook;

use Drupal\Component\Serialization\Json;
use Drupal\Core\Form\FormStateInterface;
use Drupal\Core\Hook\Attribute\Hook;
use Drupal\Core\Session\AccountInterface;
use Drupal\Core\StringTranslation\StringTranslationTrait;
use Drupal\Core\Url;

/**
 * Bouton « Auditer cette page » dans le formulaire d'édition d'un contenu.
 */
final class CopiloteHooks {

  use StringTranslationTrait;

  public function __construct(private readonly AccountInterface $currentUser) {}

  /**
   * Implements hook_form_BASE_FORM_ID_alter() for node_form.
   */
  #[Hook('form_node_form_alter')]
  public function nodeFormAlter(array &$form, FormStateInterface $form_state): void {
    $node = $form_state->getFormObject()->getEntity();
    if ($node->isNew() || !$this->currentUser->hasPermission('use valmont copilote')) {
      return;
    }
    $form['valmont_copilote'] = [
      '#type' => 'details',
      '#title' => $this->t('Copilote éditorial'),
      '#group' => 'advanced',
      '#open' => TRUE,
      '#weight' => -20,
      'audit' => [
        '#type' => 'link',
        '#title' => $this->t('Auditer cette page'),
        '#url' => Url::fromRoute('valmont_copilote.audit', ['node' => $node->id()], ['query' => ['auto' => 1]]),
        // Panneau latéral : le formulaire reste ouvert à côté, les modifications en cours ne sont pas perdues.
        '#attributes' => [
          'class' => ['button', 'button--small', 'use-ajax'],
          'data-dialog-type' => 'dialog',
          'data-dialog-renderer' => 'off_canvas',
          'data-dialog-options' => Json::encode(['width' => 560]),
        ],
        '#attached' => ['library' => ['core/drupal.dialog.ajax', 'core/drupal.dialog.off_canvas']],
      ],
      'help' => [
        '#type' => 'html_tag',
        '#tag' => 'p',
        '#value' => $this->t("L'audit porte sur la version enregistrée et publiée. Le copilote ne modifie rien."),
        '#attributes' => ['class' => ['description']],
      ],
    ];
  }

}
