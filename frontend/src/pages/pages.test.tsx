import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from '../App'
import { eventTeaser, mockFetch, teaser } from '../test/fixtures'
import { renderWithProviders } from '../test/render'

afterEach(() => vi.unstubAllGlobals())

describe('Liste des actualités', () => {
  it('pagine via l’API', async () => {
    const calls = mockFetch({
      '/api/alerts': () => ({ body: [] }),
      '/api/articles': (url) => {
        const offset = Number(url.searchParams.get('offset'))
        return { body: { items: [teaser({ nid: offset, title: `Actu offset ${offset}` })], total: 12, limit: 9, offset } }
      },
    })
    renderWithProviders(<App />, '/actualites')
    expect(await screen.findByText('Actu offset 0')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: '2' }))
    expect(await screen.findByText('Actu offset 9')).toBeInTheDocument()
    await waitFor(() => expect(calls.some((c) => c.url.searchParams.get('offset') === '9')).toBe(true))
  })
})

describe('Agenda', () => {
  it('liste tous les événements à venir', async () => {
    const calls = mockFetch({
      '/api/alerts': () => ({ body: [] }),
      '/api/events': () => ({ body: { items: [eventTeaser(), eventTeaser({ nid: 302, title: 'Vœux du maire', alias: '/agenda/voeux' })], total: 2, limit: 50, offset: 0 } }),
    })
    renderWithProviders(<App />, '/agenda')
    expect(await screen.findByRole('link', { name: 'Vœux du maire' })).toHaveAttribute('href', '/agenda/voeux')
    expect(screen.getByRole('heading', { level: 1, name: /Agenda/ })).toBeInTheDocument()
    expect(calls.find((c) => c.url.pathname === '/api/events')?.url.searchParams.get('limit')).toBe('50')
  })

  it('signale une erreur de l’API', async () => {
    mockFetch({ '/api/alerts': () => ({ body: [] }), '/api/events': () => ({ status: 503, body: { detail: 'Agenda indisponible.' } }) })
    renderWithProviders(<App />, '/agenda')
    expect(await screen.findByRole('alert')).toHaveTextContent('Agenda indisponible.')
  })
})

describe('Liste des démarches', () => {
  it('affiche chaque démarche avec son résumé', async () => {
    mockFetch({
      '/api/alerts': () => ({ body: [] }),
      '/api/demarches': () => ({ body: [teaser({ nid: 7, bundle: 'page', title: 'Listes électorales', alias: '/demarches/listes-electorales', excerpt: 'Comment s’inscrire.' })] }),
    })
    renderWithProviders(<App />, '/demarches')
    const link = await screen.findByRole('link', { name: /Listes électorales/ })
    expect(link).toHaveAttribute('href', '/demarches/listes-electorales')
    expect(link).toHaveTextContent('Comment s’inscrire.')
  })

  it('signale une erreur de l’API', async () => {
    mockFetch({ '/api/alerts': () => ({ body: [] }), '/api/demarches': () => ({ status: 503, body: { detail: 'Indisponible.' } }) })
    renderWithProviders(<App />, '/demarches')
    expect(await screen.findByRole('alert')).toHaveTextContent('Indisponible.')
  })
})
