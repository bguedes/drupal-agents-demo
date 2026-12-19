import { afterEach, describe, expect, it, vi } from 'vitest'
import { chatSse, mockFetch, teaser } from '../test/fixtures'
import { ApiError } from './client'
import { askAssistant, getArticles, getContent, sendFeedback } from './site'

afterEach(() => vi.unstubAllGlobals())

describe('API du site', () => {
  it('passe la pagination en paramètres', async () => {
    const calls = mockFetch({ '/api/articles': () => ({ body: { items: [teaser()], total: 1, limit: 3, offset: 6 } }) })
    const page = await getArticles(3, 6)
    expect(page.items[0].nid).toBe(110)
    expect(calls[0].url.searchParams.get('limit')).toBe('3')
    expect(calls[0].url.searchParams.get('offset')).toBe('6')
  })

  it('encode l’alias demandé', async () => {
    const calls = mockFetch({ '/api/content': () => ({ body: {} }) })
    await getContent('/sport/piscine')
    expect(calls[0].url.searchParams.get('alias')).toBe('/sport/piscine')
  })

  it('transmet le message d’erreur de l’API et son statut', async () => {
    mockFetch({ '/api/articles': () => ({ status: 503, body: { detail: 'Les contenus du site sont momentanément indisponibles.' } }) })
    await expect(getArticles()).rejects.toMatchObject({ status: 503, message: 'Les contenus du site sont momentanément indisponibles.' })
  })

  it('traduit 404 et coupure réseau en messages lisibles', async () => {
    mockFetch({})
    await expect(getContent('/absent')).rejects.toMatchObject({ status: 404, message: 'Contenu introuvable.' })
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    const error = await getArticles().catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).status).toBe(0)
  })
})

describe('askAssistant', () => {
  it('envoie la question nettoyée et le fil de conversation', async () => {
    const calls = mockFetch({ '/api/chat': () => chatSse('ok', 'abcdefgh') })
    await askAssistant('  Horaires ?  ', 'abcdefgh')
    expect(calls[0].init?.method).toBe('POST')
    expect(JSON.parse(String(calls[0].init?.body))).toEqual({ question: 'Horaires ?', thread_id: 'abcdefgh' })
  })

  it('transmet les étapes du flux SSE puis renvoie la réponse et sa trace', async () => {
    const trace = 'a'.repeat(32)
    mockFetch({ '/api/chat': () => chatSse('Mme Marchal.', 't1', trace, [
      ['route', { node: 'routeur', route: 'info' }],
      ['tool_call', { node: 'agent_info', name: 'search_site', args: { query: 'maire' } }],
      ['guardrail', { node: 'agent_info', name: 'liens_retires', details: [] }],
    ]) })
    const steps: string[] = []
    const reply = await askAssistant('Nom du maire ?', null, { onStep: (s) => steps.push(`${s.type}:${'name' in s ? s.name : s.route}`) })
    expect(reply).toMatchObject({ answer: 'Mme Marchal.', thread_id: 't1', trace_id: trace })
    expect(steps).toEqual(['route:info', 'tool_call:search_site', 'guardrail:liens_retires'])
  })

  it('lève le message de l’événement « error », et une erreur si le flux est coupé avant la réponse', async () => {
    mockFetch({ '/api/chat': () => ({ sse: [['start', {}], ['error', { message: 'Assistant indisponible.' }]] }) })
    await expect(askAssistant('q', null)).rejects.toMatchObject({ status: 503, message: 'Assistant indisponible.' })
    mockFetch({ '/api/chat': () => ({ sse: [['start', {}]] }) })
    await expect(askAssistant('q', null)).rejects.toBeInstanceOf(ApiError)
  })

  it('remonte le refus HTTP (429) avant le flux', async () => {
    mockFetch({ '/api/chat': () => ({ status: 429, body: { detail: 'Trop de questions.' } }) })
    await expect(askAssistant('q', null)).rejects.toMatchObject({ status: 429, message: 'Trop de questions.' })
  })

  it('envoie le retour 👍 / 👎 avec l’identifiant de trace', async () => {
    const calls = mockFetch({ '/api/feedback': () => ({ body: { recorded: true } }) })
    expect(await sendFeedback('b'.repeat(32), false)).toBe(true)
    expect(JSON.parse(String(calls[0].init?.body))).toEqual({ trace_id: 'b'.repeat(32), positive: false })
  })

  it('refuse une question vide ou trop longue sans appeler l’API', async () => {
    const calls = mockFetch({})
    await expect(askAssistant('   ', null)).rejects.toThrow('vide')
    await expect(askAssistant('x'.repeat(1001), null)).rejects.toThrow('1000')
    expect(calls).toHaveLength(0)
  })
})
