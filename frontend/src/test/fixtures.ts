import { vi } from 'vitest'
import type { ContentDetail, EventTeaser, Publication, Teaser } from '../api/types'

export function teaser(overrides: Partial<Teaser> = {}): Teaser {
  return {
    nid: 110, bundle: 'article', title: "Coupure d'eau programmée quartier de la Gare",
    alias: '/actualites/coupure-eau-quartier-gare', changed: '2026-12-08', category: 'Travaux',
    excerpt: 'Coupure le 17 décembre de 8h à 14h.', tags: ['travaux', 'eau'], ...overrides,
  }
}

export function detail(overrides: Partial<ContentDetail> = {}): ContentDetail {
  return {
    nid: 11, bundle: 'page', title: 'Piscine municipale des Tilleuls', alias: '/sport/piscine', changed: '2026-05-22',
    category: 'Sport', body_html: '<h2>Horaires</h2><p>Ouverte tous les jours.</p>', tags: ['piscine'],
    service: 'Sport', horaires: '9h-13h', meta_description: '', date_start: null, date_end: null, place: '',
    issue_number: null, period: '', published: null, ...overrides,
  }
}

export function eventTeaser(overrides: Partial<EventTeaser> = {}): EventTeaser {
  return {
    nid: 301, title: 'Concert de Noël des élèves du conservatoire', alias: '/agenda/concert-noel-conservatoire',
    category: 'Concert', excerpt: 'Concert de Noël, église Saint-Martin.', date_start: '2026-12-20', date_end: null,
    place: 'Église Saint-Martin', ...overrides,
  }
}

export function publication(overrides: Partial<Publication> = {}): Publication {
  return {
    nid: 401, title: 'Valmont le Mag n°58', alias: '/publications/valmont-le-mag-58', number: 58,
    period: 'Décembre 2026 – Janvier 2027', published: '2026-12-01',
    excerpt: 'Au sommaire : le budget 2027 expliqué.', ...overrides,
  }
}

/** Réponse simulée : JSON (body) ou flux Server-Sent Events (sse : liste [événement, données]). */
export type MockReply = { status?: number; body: unknown } | { sse: readonly (readonly [string, unknown])[] }
type Handler = (url: URL, init?: RequestInit) => MockReply | Promise<MockReply>

/** Flux SSE de POST /api/chat : étapes éventuelles, puis la réponse. */
export function chatSse(answer: string, threadId: string, traceId: string | null = null,
  steps: readonly (readonly [string, unknown])[] = []): MockReply {
  return { sse: [['start', { thread_id: threadId, mode: 'citoyen' }], ...steps,
    ['answer', { answer, thread_id: threadId, trace_id: traceId, trace_url: null }]] }
}

/** Remplace fetch par un routeur de réponses : { '/api/articles': handler, ... } */
export function mockFetch(routes: Record<string, Handler>) {
  const calls: { url: URL; init?: RequestInit }[] = []
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost')
    calls.push({ url, init })
    const handler = routes[url.pathname]
    if (!handler) return new Response(JSON.stringify({ detail: 'Not Found' }), { status: 404 })
    const reply = await handler(url, init)
    if ('sse' in reply) {
      const text = reply.sse.map(([event, data]) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`).join(': ping\n\n')
      return new Response(text, { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
    }
    const { status = 200, body } = reply
    return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
  })
  vi.stubGlobal('fetch', fn)
  return calls
}
