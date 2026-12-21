<?php

declare(strict_types=1);

namespace Drupal\valmont_copilote;

/**
 * Échec d'un appel au copilote ; le message est affichable au contributeur.
 */
final class CopiloteException extends \RuntimeException {}
