<?php

declare(strict_types=1);

namespace Drupal\valmont_copilote\Controller;

use Drupal\Core\Controller\ControllerBase;
use Drupal\Core\Datetime\DateFormatterInterface;
use Drupal\Core\Url;
use Drupal\node\NodeInterface;
use Drupal\valmont_copilote\ContentReview;
use Drupal\valmont_copilote\CopiloteClient;
use Drupal\valmont_copilote\CopiloteException;
use Symfony\Component\HttpFoundation\JsonResponse;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpFoundation\StreamedResponse;

/**
 * Écrans du copilote éditorial et relais vers l'API des agents. Aucune route n'écrit dans les contenus.
 */
final class CopiloteController extends ControllerBase {

  private const SUGGESTIONS = [
    'Vérifie la cohérence des tarifs de la cantine sur le site',
    'Les tarifs du conservatoire sont-ils cohérents ?',
    'Vérifie la cohérence du tarif de la carte résident sur le site',
  ];

  public function __construct(
    private readonly CopiloteClient $client,
    private readonly ContentReview $review,
    private readonly DateFormatterInterface $dateFormatter,
  ) {}

  /**
   * Tableau de bord : chat, puis contenus à revoir.
   */
  public function dashboard(): array {
    $months = $this->review->staleMonths();
    $rows = [];
    foreach ($this->review->toReview() as ['node' => $node, 'age' => $age, 'stale' => $stale, 'no_meta' => $no_meta]) {
      $reasons = array_filter([
        $stale ? $this->t('Ancien (@age mois)', ['@age' => $age]) : NULL,
        $no_meta ? $this->t('Sans meta description') : NULL,
      ]);
      $links = ['audit' => ['title' => $this->t('Auditer'), 'url' => $this->auditUrl($node)]];
      if ($node->access('update')) {
        $links['edit'] = ['title' => $this->t('Modifier'), 'url' => $node->toUrl('edit-form')];
      }
      $rows[] = [
        $node->toLink(),
        $node->type->entity->label(),
        $this->dateFormatter->format($node->getChangedTime(), 'custom', 'd/m/Y'),
        implode(', ', $reasons),
        ['data' => ['#type' => 'operations', '#links' => $links]],
      ];
    }
    return [
      'chat' => $this->panel($this->t('Posez une question sur les contenus du site'), array_combine(self::SUGGESTIONS, self::SUGGESTIONS)),
      'title' => ['#type' => 'html_tag', '#tag' => 'h2', '#value' => $this->t('Contenus à revoir (@n)', ['@n' => count($rows)])],
      'help' => [
        '#type' => 'html_tag',
        '#tag' => 'p',
        '#value' => $this->t('Contenus publiés non mis à jour depuis @m mois ou plus, ou sans meta description. Liste calculée par Drupal, sans IA.', ['@m' => $months]),
      ],
      'table' => [
        '#type' => 'table',
        '#header' => [$this->t('Titre'), $this->t('Type'), $this->t('Mis à jour'), $this->t('À revoir'), $this->t('Actions')],
        '#rows' => $rows,
        '#empty' => $this->t('Aucun contenu à revoir.'),
      ],
      '#cache' => ['max-age' => 0],
    ];
  }

  /**
   * Audit d'une page : onglet « Copilote » du contenu, ou panneau latéral du formulaire d'édition.
   */
  public function audit(NodeInterface $node, Request $request): array {
    if (!$node->isPublished()) {
      return [
        '#markup' => $this->t('Ce contenu n\'est pas publié : le copilote ne lit que les contenus publiés.'),
        '#cache' => ['max-age' => 0],
      ];
    }
    $coherence = [
      (string) $this->t('Vérifier la cohérence avec le site') => "Vérifie la cohérence des informations de la page « {$node->label()} » avec le reste du site",
    ];
    return $this->panel($this->t('Posez une question sur cette page'), $coherence, $node, $request->query->getBoolean('auto'));
  }

  /**
   * Relais d'un tour de conversation : le flux SSE de l'API est transmis tel quel.
   */
  public function chat(Request $request): Response {
    $data = json_decode($request->getContent(), TRUE);
    $question = is_string($data['question'] ?? NULL) ? trim($data['question']) : '';
    $thread = $data['thread_id'] ?? NULL;
    if ($thread !== NULL && (!is_string($thread) || !preg_match('/^[0-9a-f]{32}$/D', $thread))) {
      return $this->failure('Conversation inconnue.', 400);
    }
    if (isset($data['audit'])) {
      $node = is_int($data['audit']) ? $this->entityTypeManager()->getStorage('node')->load($data['audit']) : NULL;
      if (!$node instanceof NodeInterface || !$node->isPublished() || !$node->access('view')) {
        return $this->failure('Contenu introuvable ou non publié.', 404);
      }
      $question = $this->auditQuestion($node);
    }
    if ($question === '') {
      return $this->failure('La question est vide.', 400);
    }
    try {
      $body = $this->client->chat($question, $thread)->getBody();
    }
    catch (CopiloteException $e) {
      return $this->failure($e->getMessage(), 502);
    }
    return new StreamedResponse(static function () use ($body): void {
      while (ob_get_level() > 0) {
        ob_end_flush();
      }
      try {
        while (!$body->eof()) {
          echo $body->read(8192);
          flush();
        }
      }
      catch (\RuntimeException) {
        // API coupée en cours de réponse : le flux s'arrête sans « answer », le navigateur l'affiche.
      }
      finally {
        $body->close();
      }
    }, 200, [
      'Content-Type' => 'text/event-stream; charset=utf-8',
      'Cache-Control' => 'no-cache, private',
      'X-Accel-Buffering' => 'no',
    ]);
  }

  /**
   * Fait relire les contenus publiés par l'API, après une correction dans Drupal.
   */
  public function refresh(): JsonResponse {
    try {
      return new JsonResponse(['chunks' => $this->client->refresh()]);
    }
    catch (CopiloteException $e) {
      return $this->failure($e->getMessage(), 502);
    }
  }

  private function failure(string $message, int $status): JsonResponse {
    return new JsonResponse(['message' => $message], $status);
  }

  private function auditUrl(NodeInterface $node): Url {
    return Url::fromRoute('valmont_copilote.audit', ['node' => $node->id()], ['query' => ['auto' => 1]]);
  }

  /**
   * Question d'audit : l'alias désigne la page sans ambiguïté pour l'outil audit_page.
   */
  private function auditQuestion(NodeInterface $node): string {
    $path = parse_url($node->toUrl()->toString(TRUE)->getGeneratedUrl(), PHP_URL_PATH);
    return "Audite la page $path (« {$node->label()} ») et propose une version à jour en langage clair.";
  }

  /**
   * Panneau de dialogue, animé par js/panel.js. Suggestions : libellé du bouton => question envoyée.
   */
  private function panel(\Stringable $placeholder, array $suggestions, ?NodeInterface $node = NULL, bool $auto = FALSE): array {
    return [
      '#type' => 'inline_template',
      '#template' => <<<'TWIG'
        <div class="copilote" data-copilote{% if nid %} data-audit="{{ nid }}"{% endif %}{% if auto %} data-auto{% endif %}>
          <p class="copilote__notice">{{ 'Le copilote lit les contenus publiés et ne modifie rien. Relisez ses propositions avant de les utiliser.'|t }}</p>
          <div class="copilote__actions">
            {% if nid %}<button type="button" class="button button--primary" data-ask-audit>{{ 'Auditer cette page'|t }}</button>{% endif %}
            {% for label, question in suggestions %}<button type="button" class="button button--small" data-ask="{{ question }}">{{ label }}</button>{% endfor %}
            <button type="button" class="button button--small" data-refresh title="{{ 'À utiliser après avoir enregistré une correction'|t }}">{{ 'Relire le site'|t }}</button>
          </div>
          <div class="copilote__log" data-log></div>
          <p class="copilote__status" data-status role="status"></p>
          <form class="copilote__form" data-form>
            <textarea class="form-textarea form-element" name="question" rows="2" maxlength="{{ max }}" required aria-label="{{ placeholder }}" placeholder="{{ placeholder }}"></textarea>
            <button type="submit" class="button">{{ 'Envoyer'|t }}</button>
          </form>
        </div>
        TWIG,
      '#context' => [
        'nid' => $node?->id(),
        'auto' => $auto,
        'suggestions' => $suggestions,
        'placeholder' => $placeholder,
        'max' => 1000,
      ],
      '#attached' => [
        'library' => ['valmont_copilote/panel'],
        'drupalSettings' => [
          'valmontCopilote' => [
            'chat' => Url::fromRoute('valmont_copilote.chat')->toString(),
            'refresh' => Url::fromRoute('valmont_copilote.refresh')->toString(),
            'token' => Url::fromRoute('system.csrftoken')->toString(),
          ],
        ],
      ],
      '#cache' => ['max-age' => 0],
    ];
  }

}
