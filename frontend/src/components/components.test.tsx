import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { App } from '../App'
import { chatSse, detail, eventTeaser, type MockReply, mockFetch, publication, teaser } from '../test/fixtures'
import { renderWithProviders } from '../test/render'
import { FlashInfo } from './layout/FlashInfo'
import { NewsCard } from './ui/NewsCard'

const EVENTS = [
  eventTeaser(),
  eventTeaser({ nid: 305, title: 'Exposition photo', alias: '/agenda/expo', category: 'Exposition', date_start: '2027-02-01',
    date_end: '2027-02-28', place: "Hall de l'hôtel de ville" }),
]
const ARTICLES = Array.from({ length: 8 }, (_, i) => teaser({ nid: 100 + i, title: `Actualité ${i}`, alias: `/actualites/a${i}` }))

function siteApi(extra: Parameters<typeof mockFetch>[0] = {}) {
  return mockFetch({
    '/api/alerts': () => ({ body: [teaser()] }),
    '/api/articles': () => ({ body: { items: ARTICLES, total: 8, limit: 8, offset: 0 } }),
    '/api/demarches': () => ({ body: [teaser({ nid: 3, bundle: 'page', title: "Carte d'identité et passeport", alias: '/demarches/carte-identite-passeport' })] }),
    '/api/events': () => ({ body: { items: EVENTS, total: 2, limit: 4, offset: 0 } }),
    '/api/publications': () => ({ body: [publication()] }),
    ...extra,
  })
}

beforeEach(() => sessionStorage.clear())
afterEach(() => vi.unstubAllGlobals())

describe('NewsCard', () => {
  it('affiche rubrique, date, titre et lien vers l’alias Drupal', () => {
    renderWithProviders(<NewsCard item={teaser()} />)
    const link = screen.getByRole('link')
    expect(link).toHaveAttribute('href', '/actualites/coupure-eau-quartier-gare')
    expect(within(link).getByText('Travaux')).toBeInTheDocument()
    expect(within(link).getByText('8 décembre 2026')).toBeInTheDocument()
  })
})

describe('FlashInfo', () => {
  it('affiche les alertes puis se masque', async () => {
    siteApi()
    renderWithProviders(<FlashInfo />)
    expect(await screen.findByRole('link', { name: /Coupure d'eau/ })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Masquer les informations' }))
    expect(screen.queryByRole('link', { name: /Coupure d'eau/ })).toBeNull()
  })

  it('ne s’affiche pas si l’API est en erreur', async () => {
    const calls = siteApi({ '/api/alerts': () => ({ status: 503, body: { detail: 'down' } }) })
    renderWithProviders(<FlashInfo />)
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(screen.queryByRole('region', { name: 'Informations importantes' })).toBeNull()
  })
})

describe('Accueil', () => {
  it('assemble carrousel, actualités et démarches depuis l’API', async () => {
    siteApi()
    renderWithProviders(<App />)
    expect(await screen.findByText('Actualité 0', { selector: '.hero__title' })).toBeInTheDocument()
    const news = screen.getByRole('region', { name: /Actualités/ })
    expect(within(news).getAllByRole('link', { name: /Actualité \d/ })).toHaveLength(5) // 3 en carrousel, 5 en grille
    expect(await screen.findByRole('link', { name: "Carte d'identité et passeport" })).toBeInTheDocument()
  })

  it('affiche l’agenda et le dernier magazine depuis Drupal', async () => {
    siteApi()
    renderWithProviders(<App />)
    const agenda = await screen.findByRole('region', { name: /Agenda/ })
    const concert = await within(agenda).findByRole('link', { name: 'Concert de Noël des élèves du conservatoire' })
    expect(concert).toHaveAttribute('href', '/agenda/concert-noel-conservatoire')
    expect(within(agenda).getByText('Église Saint-Martin')).toBeInTheDocument()
    expect(within(agenda).getByText('du 1er février 2027 au 28 février 2027')).toBeInTheDocument()
    expect(within(agenda).getByRole('link', { name: 'Tout l\'agenda' })).toHaveAttribute('href', '/agenda')
    const mag = screen.getByRole('region', { name: /À lire/ })
    expect(await within(mag).findByRole('heading', { name: 'Valmont le Mag n°58' })).toBeInTheDocument()
    expect(within(mag).getByRole('img', { name: 'Couverture de Valmont le Mag n°58' })).toHaveTextContent('LE MAG · N°58')
    expect(within(mag).getByRole('link', { name: 'Lire le sommaire' })).toHaveAttribute('href', '/publications/valmont-le-mag-58')
  })

  it('agenda vide ou magazine indisponible : message dans la section, sans casser l’accueil', async () => {
    siteApi({
      '/api/events': () => ({ body: { items: [], total: 0, limit: 4, offset: 0 } }),
      '/api/publications': () => ({ status: 503, body: { detail: 'Magazine indisponible.' } }),
    })
    renderWithProviders(<App />)
    expect(await screen.findByText('Aucun événement à venir pour le moment.')).toBeInTheDocument()
    const mag = screen.getByRole('region', { name: /À lire/ })
    expect(await within(mag).findByRole('alert')).toHaveTextContent('Magazine indisponible.')
    expect(await screen.findByText('Actualité 0', { selector: '.hero__title' })).toBeInTheDocument()
  })

  it('affiche un message clair si les actualités sont indisponibles', async () => {
    siteApi({ '/api/articles': () => ({ status: 503, body: { detail: 'Les contenus du site sont momentanément indisponibles.' } }) })
    renderWithProviders(<App />)
    expect(await screen.findByRole('alert')).toHaveTextContent('momentanément indisponibles')
  })
})

describe('Page de contenu', () => {
  it('affiche un contenu Drupal nettoyé, avec fil d’Ariane et encadrés', async () => {
    siteApi({ '/api/content': () => ({ body: detail({ body_html: '<p>Ouverte.</p><script>alert(1)</script>' }) }) })
    const { container } = renderWithProviders(<App />, '/sport/piscine')
    expect(await screen.findByRole('heading', { level: 1, name: 'Piscine municipale des Tilleuls' })).toBeInTheDocument()
    expect(screen.getByText('9h-13h')).toBeInTheDocument()
    expect(container.querySelector('.content__body script')).toBeNull()
    expect(document.title).toContain('Piscine municipale des Tilleuls')
  })

  it('affiche date et lieu d’un événement, avec l’agenda dans le fil d’Ariane', async () => {
    siteApi({ '/api/content': () => ({ body: detail({
      bundle: 'evenement', title: 'Exposition photo', alias: '/agenda/expo', category: 'Exposition', service: '', horaires: '',
      date_start: '2027-02-01', date_end: '2027-02-28', place: "Hall de l'hôtel de ville" }) }) })
    renderWithProviders(<App />, '/agenda/expo')
    expect(await screen.findByRole('heading', { level: 1, name: 'Exposition photo' })).toBeInTheDocument()
    expect(screen.getByText('du 1er février 2027 au 28 février 2027')).toHaveAttribute('datetime', '2027-02-01')
    expect(screen.getByText("Hall de l'hôtel de ville")).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Agenda' , current: false })).toBeInTheDocument()
  })

  it('affiche numéro, période et date de parution d’une publication', async () => {
    siteApi({ '/api/content': () => ({ body: detail({
      bundle: 'publication', title: 'Valmont le Mag n°58', alias: '/publications/valmont-le-mag-58', service: '', horaires: '',
      issue_number: 58, period: 'Décembre 2026 – Janvier 2027', published: '2026-12-01' }) }) })
    renderWithProviders(<App />, '/publications/valmont-le-mag-58')
    expect(await screen.findByRole('heading', { name: 'Numéro 58' })).toBeInTheDocument()
    expect(screen.getByText(/Paru le 1er décembre 2026/)).toBeInTheDocument()
  })

  it('affiche la page introuvable sur 404', async () => {
    siteApi()
    renderWithProviders(<App />, '/nexiste/pas')
    expect(await screen.findByRole('heading', { level: 1, name: 'Page introuvable' })).toBeInTheDocument()
  })
})

describe('Assistant', () => {
  it('pose une question, affiche la réponse avec ses liens et garde le fil', async () => {
    const calls = siteApi({
      '/api/chat': () => chatSse('Le samedi de 9h à 12h. Voir [Contacter la mairie](/mairie/contact).', 'thread-123'),
    })
    renderWithProviders(<App />)
    await userEvent.click(screen.getByRole('button', { name: "Ouvrir l'assistant" }))
    const dialog = screen.getByRole('dialog', { name: 'Assistant de la ville' })
    await userEvent.type(within(dialog).getByLabelText('Votre question'), 'Horaires le samedi ?{Enter}')
    expect(await within(dialog).findByRole('link', { name: 'Contacter la mairie' })).toHaveAttribute('href', '/mairie/contact')
    expect(sessionStorage.getItem('valmont.assistant.thread')).toBe('thread-123')

    await userEvent.type(within(dialog).getByLabelText('Votre question'), 'Et le dimanche ?{Enter}')
    await waitFor(() => expect(calls.filter((c) => c.url.pathname === '/api/chat')).toHaveLength(2))
    const last = calls.filter((c) => c.url.pathname === '/api/chat')[1]
    expect(JSON.parse(String(last.init?.body)).thread_id).toBe('thread-123')
  })

  it('affiche l’étape en cours pendant la réponse, puis propose 👍 / 👎 envoyé à Langfuse', async () => {
    const trace = 'c'.repeat(32)
    let release: (v: MockReply) => void = () => {}
    const calls = siteApi({
      '/api/chat': () => new Promise((resolve) => { release = resolve }),
      '/api/feedback': () => ({ body: { recorded: true } }),
    })
    renderWithProviders(<App />)
    await userEvent.click(screen.getByRole('button', { name: "Ouvrir l'assistant" }))
    const dialog = screen.getByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText('Votre question'), 'Nom du maire ?{Enter}')
    expect(await within(dialog).findByRole('status')).toHaveTextContent("L'assistant consulte le site…")
    release(chatSse('Le maire est Mme Hélène Marchal.', 'thread-789', trace,
      [['tool_call', { node: 'agent_info', name: 'search_site', args: {} }]]))
    expect(await within(dialog).findByText('Le maire est Mme Hélène Marchal.')).toBeInTheDocument()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Réponse utile' }))
    expect(within(dialog).getByText('Merci pour votre retour.')).toBeInTheDocument()
    await waitFor(() => expect(calls.some((c) => c.url.pathname === '/api/feedback')).toBe(true))
    const sent = calls.find((c) => c.url.pathname === '/api/feedback')
    expect(JSON.parse(String(sent?.init?.body))).toEqual({ trace_id: trace, positive: true })
  })

  it('sans trace Langfuse, pas de boutons de retour', async () => {
    siteApi({ '/api/chat': () => chatSse('Réponse sans trace.', 'thread-000') })
    renderWithProviders(<App />)
    await userEvent.click(screen.getByRole('button', { name: "Ouvrir l'assistant" }))
    const dialog = screen.getByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText('Votre question'), 'q{Enter}')
    expect(await within(dialog).findByText('Réponse sans trace.')).toBeInTheDocument()
    expect(within(dialog).queryByRole('button', { name: 'Réponse utile' })).toBeNull()
  })

  it('affiche l’erreur si l’assistant est indisponible, et se ferme avec Échap', async () => {
    siteApi({ '/api/chat': () => ({ status: 503, body: { detail: "L'assistant est momentanément indisponible." } }) })
    renderWithProviders(<App />)
    await userEvent.click(screen.getByRole('button', { name: "Ouvrir l'assistant" }))
    const dialog = screen.getByRole('dialog')
    await userEvent.click(within(dialog).getByRole('button', { name: /horaires de la mairie le samedi/ }))
    expect(await screen.findByText("L'assistant est momentanément indisponible.")).toBeInTheDocument()
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('le bloc de l’accueil ouvre la conversation', async () => {
    siteApi({ '/api/chat': () => chatSse('Réponse.', 'thread-456') })
    renderWithProviders(<App />)
    const block = (await screen.findByRole('heading', { name: /Demandez à l'assistant/ })).closest('.assist') as HTMLElement
    await userEvent.type(within(block).getByLabelText('Votre question'), 'Tarifs cantine ?{Enter}')
    expect(await screen.findByRole('dialog')).toHaveTextContent('Réponse.')
  })

  it('« Recommencer » pendant une réponse ignore la réponse tardive et oublie le fil', async () => {
    let release: (v: MockReply) => void = () => {}
    const calls = siteApi({ '/api/chat': () => new Promise((resolve) => { release = resolve }) })
    renderWithProviders(<App />)
    await userEvent.click(screen.getByRole('button', { name: "Ouvrir l'assistant" }))
    const dialog = screen.getByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText('Votre question'), 'Question lente{Enter}')
    await waitFor(() => expect(calls.some((c) => c.url.pathname === '/api/chat')).toBe(true))
    await userEvent.click(within(dialog).getByRole('button', { name: 'Recommencer' }))
    release(chatSse('Réponse tardive', '0123456789abcdef0123456789abcdef'))
    await new Promise((r) => setTimeout(r, 20))
    expect(screen.queryByText('Réponse tardive')).toBeNull()
    expect(sessionStorage.getItem('valmont.assistant.thread')).toBeNull()
    expect(within(dialog).getByLabelText('Votre question')).toBeEnabled()
  })

  it('garde le texte saisi si une réponse est déjà en cours', async () => {
    siteApi({ '/api/chat': () => new Promise(() => {}) })
    renderWithProviders(<App />)
    const block = (await screen.findByRole('heading', { name: /Demandez à l'assistant/ })).closest('.assist') as HTMLElement
    const input = within(block).getByLabelText('Votre question')
    await userEvent.type(input, 'Première{Enter}')
    await userEvent.type(input, 'Deuxième{Enter}')
    expect(input).toHaveValue('Deuxième')
    expect(within(block).getByRole('button', { name: 'Envoyer' })).toBeDisabled()
  })

  it('rend le focus au bouton flottant à la fermeture, sans le voler au chargement', async () => {
    siteApi()
    renderWithProviders(<App />)
    expect(document.activeElement).toBe(document.body)
    await userEvent.click(screen.getByRole('button', { name: "Ouvrir l'assistant" }))
    await userEvent.click(screen.getByRole('button', { name: "Fermer l'assistant" }))
    expect(document.activeElement).toBe(screen.getByRole('button', { name: "Ouvrir l'assistant" }))
  })
})
