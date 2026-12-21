<?php

declare(strict_types=1);

namespace Drupal\valmont_copilote;

use Drupal\Core\Site\Settings;
use GuzzleHttp\ClientInterface;
use GuzzleHttp\Exception\GuzzleException;
use Psr\Http\Message\ResponseInterface;
use Psr\Log\LoggerInterface;
use Symfony\Component\DependencyInjection\Attribute\Autowire;

/**
 * Appelle l'API des agents. Le jeton interne ne quitte jamais le serveur.
 *
 * Réglages : $settings['valmont_copilote.api_url'] et $settings['valmont_copilote.api_token'] dans settings.php,
 * sinon les variables d'environnement COPILOTE_API_URL et API_ADMIN_TOKEN (docker-compose.yml).
 */
final class CopiloteClient {

  public function __construct(
    private readonly ClientInterface $httpClient,
    #[Autowire(service: 'logger.channel.default')]
    private readonly LoggerInterface $logger,
  ) {}

  /**
   * Lance un tour du copilote ; le corps de la réponse est le flux SSE de l'API, lu au fil de l'eau.
   */
  public function chat(string $question, ?string $threadId): ResponseInterface {
    return $this->post('/api/chat', [
      // Mode imposé ici : le navigateur ne le choisit pas.
      'json' => array_filter(['question' => $question, 'mode' => 'editorial', 'thread_id' => $threadId]),
      'stream' => TRUE,
      'timeout' => 0,
      // L'API envoie un « ping » toutes les 15 s : au-delà d'une minute de silence, elle est tombée.
      'read_timeout' => 60,
    ]);
  }

  /**
   * Fait relire les contenus de Drupal par l'API. Ne modifie rien dans Drupal.
   */
  public function refresh(): int {
    $data = json_decode((string) $this->post('/api/reindex', ['timeout' => 180])->getBody(), TRUE);
    return (int) ($data['chunks'] ?? 0);
  }

  /**
   * POST authentifié ; toute erreur devient une CopiloteException avec un message affichable.
   */
  private function post(string $path, array $options): ResponseInterface {
    $token = $this->setting('api_token', 'API_ADMIN_TOKEN');
    if ($token === '') {
      throw new CopiloteException("Copilote non configuré : jeton API_ADMIN_TOKEN absent.");
    }
    $url = rtrim($this->setting('api_url', 'COPILOTE_API_URL') ?: 'http://api:8000', '/');
    try {
      $response = $this->httpClient->request('POST', $url . $path, $options + [
        'headers' => ['Authorization' => "Bearer $token"],
        'connect_timeout' => 5,
        'http_errors' => FALSE,
        // Pas de redirection : le jeton ne doit partir que vers l'adresse configurée.
        'allow_redirects' => FALSE,
      ]);
    }
    catch (GuzzleException $e) {
      $this->logger->error('Copilote : API injoignable sur @url (@error)', ['@url' => $url, '@error' => $e->getMessage()]);
      throw new CopiloteException("Le copilote ne répond pas. Vérifiez que l'API des agents est démarrée.", 0, $e);
    }
    $status = $response->getStatusCode();
    if ($status === 200) {
      return $response;
    }
    $this->logger->error('Copilote : réponse @status de l\'API sur @path', ['@status' => $status, '@path' => $path]);
    throw new CopiloteException(match (TRUE) {
      $status === 401, $status === 403 => "L'API refuse le jeton de Drupal : vérifiez API_ADMIN_TOKEN.",
      $status === 422 => 'Question vide ou trop longue.',
      $status === 429 => 'Le copilote est déjà très sollicité. Réessayez dans une minute.',
      default => 'Le copilote est momentanément indisponible.',
    });
  }

  private function setting(string $name, string $env): string {
    return (string) (Settings::get("valmont_copilote.$name") ?: getenv($env) ?: '');
  }

}
