export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export const FALLBACK_MESSAGE = 'Le service est momentanément indisponible. Réessayez dans quelques instants.'
export const TIMEOUT_MESSAGE = 'La réponse tarde trop. Réessayez dans quelques instants.'

/** Extrait le message lisible d'une erreur FastAPI ({"detail": "..."} ou liste de validations). */
function readDetail(body: unknown): string | null {
  if (!body || typeof body !== 'object' || !('detail' in body)) return null
  const { detail } = body as { detail: unknown }
  if (typeof detail === 'string') return detail
  return null
}

/** Envoie la requête ; erreurs réseau, délai dépassé et réponses en erreur deviennent des ApiError lisibles. */
async function send(path: string, init: RequestInit | undefined, accept: string): Promise<Response> {
  let response: Response
  try {
    response = await fetch(path, {
      ...init,
      headers: { Accept: accept, ...(init?.body ? { 'Content-Type': 'application/json' } : {}) },
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error // annulation volontaire
    if (error instanceof DOMException && error.name === 'TimeoutError') throw new ApiError(0, TIMEOUT_MESSAGE)
    throw new ApiError(0, FALLBACK_MESSAGE)
  }
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null)
    const message = response.status === 404 ? 'Contenu introuvable.' : readDetail(body) ?? FALLBACK_MESSAGE
    throw new ApiError(response.status, message)
  }
  return response
}

export async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await send(path, init, 'application/json')
  return (await response.json().catch(() => null)) as T
}

/** Ouvre un flux Server-Sent Events (réponse text/event-stream) ; les erreurs HTTP sont levées avant le flux. */
export async function openEventStream(path: string, init?: RequestInit): Promise<ReadableStream<Uint8Array>> {
  const response = await send(path, init, 'text/event-stream')
  if (!response.body) throw new ApiError(0, FALLBACK_MESSAGE)
  return response.body
}
