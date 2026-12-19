import { ApiError, FALLBACK_MESSAGE, openEventStream, requestJson } from './client'
import { readSse } from './sse'
import type { ArticlePage, ChatReply, ChatStep, ContentDetail, EventPage, Publication, Teaser } from './types'

export const MAX_QUESTION_CHARS = 1000
export const CHAT_TIMEOUT_MS = 120_000 // un LLM local peut être lent, mais pas indéfiniment

export function getArticles(limit = 10, offset = 0, signal?: AbortSignal): Promise<ArticlePage> {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  return requestJson(`/api/articles?${params}`, { signal })
}

export function getAlerts(signal?: AbortSignal): Promise<Teaser[]> {
  return requestJson('/api/alerts', { signal })
}

export function getEvents(limit = 4, offset = 0, signal?: AbortSignal): Promise<EventPage> {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  return requestJson(`/api/events?${params}`, { signal })
}

export function getPublications(limit = 1, signal?: AbortSignal): Promise<Publication[]> {
  return requestJson(`/api/publications?${new URLSearchParams({ limit: String(limit) })}`, { signal })
}

export function getDemarches(signal?: AbortSignal): Promise<Teaser[]> {
  return requestJson('/api/demarches', { signal })
}

export function getContent(alias: string, signal?: AbortSignal): Promise<ContentDetail> {
  return requestJson(`/api/content?${new URLSearchParams({ alias })}`, { signal })
}

interface AskOptions {
  signal?: AbortSignal
  /** Reçoit chaque étape des agents pendant que la réponse se prépare (flux SSE). */
  onStep?: (step: ChatStep) => void
}

const STEP_EVENTS = new Set(['route', 'tool_call', 'tool_result', 'guardrail'])

/** Pose une question à l'assistant citoyen : POST /api/chat, réponse diffusée en Server-Sent Events. */
export async function askAssistant(question: string, threadId: string | null, options: AskOptions = {}): Promise<ChatReply> {
  const trimmed = question.trim()
  if (!trimmed) throw new Error('La question est vide.')
  if (trimmed.length > MAX_QUESTION_CHARS) throw new Error(`La question dépasse ${MAX_QUESTION_CHARS} caractères.`)
  const timeout = AbortSignal.timeout(CHAT_TIMEOUT_MS)
  const stream = await openEventStream('/api/chat', {
    method: 'POST',
    signal: options.signal ? AbortSignal.any([options.signal, timeout]) : timeout,
    body: JSON.stringify({ question: trimmed, ...(threadId ? { thread_id: threadId } : {}) }),
  })
  let reply: ChatReply | null = null
  let failure: string | null = null
  try {
    await readSse(stream, ({ event, data }) => {
      const payload = data as Record<string, unknown>
      if (event === 'answer') reply = payload as unknown as ChatReply
      else if (event === 'error') failure = typeof payload.message === 'string' ? payload.message : FALLBACK_MESSAGE
      else if (STEP_EVENTS.has(event)) options.onStep?.({ type: event, ...payload } as ChatStep)
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, error instanceof DOMException && error.name === 'TimeoutError'
      ? 'La réponse tarde trop. Réessayez dans quelques instants.' : FALLBACK_MESSAGE)
  }
  if (failure) throw new ApiError(503, failure)
  if (!reply) throw new ApiError(0, FALLBACK_MESSAGE) // flux coupé avant la réponse
  return reply
}

/** Retour 👍 / 👎 sur une réponse (score Langfuse). Sans gravité si l'envoi échoue. */
export async function sendFeedback(traceId: string, positive: boolean): Promise<boolean> {
  const result = await requestJson<{ recorded: boolean }>('/api/feedback', {
    method: 'POST',
    body: JSON.stringify({ trace_id: traceId, positive }),
  })
  return result.recorded
}
