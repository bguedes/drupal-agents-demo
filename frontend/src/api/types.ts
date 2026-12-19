// Contrats de l'API FastAPI : générés à partir de ses modèles Pydantic (schema.gen.ts), jamais recopiés à la main.
// Après une modification d'un modèle côté API : python scripts/export_openapi.py, puis npm run typecheck.
import type {
  AnswerEvent,
  DetailOut,
  EventOut,
  EventPage,
  GuardrailEvent,
  Page,
  PublicationOut,
  RouteEvent,
  TeaserOut,
  ToolCallEvent,
  ToolResultEvent,
} from './schema.gen'

/** Résumé d'un contenu Drupal (actualité, démarche, alerte...). */
export type Teaser = TeaserOut

/** Contenu complet, affiché par la page de contenu. */
export type ContentDetail = DetailOut

/** Type Drupal « evenement » : une entrée de l'agenda. */
export type EventTeaser = EventOut

/** Type Drupal « publication » : un numéro du magazine municipal. */
export type Publication = PublicationOut

/** Listes paginées renvoyées par /api/articles et /api/events. */
export type ArticlePage = Page
export type { EventPage }

/** Événement « answer » du flux SSE de POST /api/chat. */
export type ChatReply = AnswerEvent

/** Étapes intermédiaires du flux SSE, avec le nom de l'événement dans `type`. */
export type ChatStep =
  | ({ type: 'route' } & RouteEvent)
  | ({ type: 'tool_call' } & ToolCallEvent)
  | ({ type: 'tool_result' } & ToolResultEvent)
  | ({ type: 'guardrail' } & GuardrailEvent)
