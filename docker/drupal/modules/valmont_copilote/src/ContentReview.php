<?php

declare(strict_types=1);

namespace Drupal\valmont_copilote;

use Drupal\Core\Entity\EntityTypeManagerInterface;
use Drupal\node\NodeInterface;

/**
 * Contenus à revoir, calculés sans LLM : mêmes règles que l'outil list_stale_content des agents (server/tools/editorial.py).
 */
final class ContentReview {

  /**
   * Types de contenu lus par les agents (DRUPAL_BUNDLES dans server/core/config.py).
   */
  private const BUNDLES = ['page', 'article', 'faq', 'evenement', 'publication'];

  public function __construct(private readonly EntityTypeManagerInterface $entityTypeManager) {}

  /**
   * Seuil d'ancienneté de la politique éditoriale, en mois (STALE_MONTHS du fichier .env).
   */
  public function staleMonths(): int {
    return max(1, (int) (getenv('STALE_MONTHS') ?: 12));
  }

  /**
   * Contenus publiés à revoir, du plus ancien au plus récent.
   *
   * @return array{node: \Drupal\node\NodeInterface, age: int, stale: bool, no_meta: bool}[]
   */
  public function toReview(): array {
    $storage = $this->entityTypeManager->getStorage('node');
    $ids = $storage->getQuery()
      ->accessCheck(TRUE)
      ->condition('status', NodeInterface::PUBLISHED)
      ->condition('type', self::BUNDLES, 'IN')
      ->sort('changed')
      ->execute();
    $today = new \DateTimeImmutable(getenv('TODAY') ?: 'today');
    $rows = [];
    foreach ($storage->loadMultiple($ids) as $node) {
      $age = self::ageInMonths((new \DateTimeImmutable())->setTimestamp((int) $node->getChangedTime()), $today);
      $stale = $age >= $this->staleMonths();
      $no_meta = $node->hasField('field_meta_description')
        && trim((string) $node->get('field_meta_description')->value) === '';
      if ($stale || $no_meta) {
        $rows[] = ['node' => $node, 'age' => $age, 'stale' => $stale, 'no_meta' => $no_meta];
      }
    }
    return $rows;
  }

  /**
   * Ancienneté en mois de 30 jours, comme les agents : le tableau et le chat donnent le même chiffre.
   */
  public static function ageInMonths(\DateTimeImmutable $changed, \DateTimeImmutable $today): int {
    $days = $changed->setTime(0, 0)->diff($today->setTime(0, 0));
    return $days->invert ? 0 : intdiv((int) $days->days, 30);
  }

}
