import DOMPurify from 'dompurify'

const ALLOWED_TAGS = ['p', 'br', 'h2', 'h3', 'h4', 'ul', 'ol', 'li', 'strong', 'em', 'a', 'table', 'thead', 'tbody', 'tr', 'th', 'td', 'blockquote']

/** Nettoie le HTML du corps Drupal avant affichage : balises éditoriales uniquement, pas de script ni d'attribut d'événement. */
export function sanitizeDrupalHtml(html: string): string {
  return DOMPurify.sanitize(html, { ALLOWED_TAGS, ALLOWED_ATTR: ['href', 'title'] })
}
