import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { Markdown } from './markdown'

const renderMd = (text: string) => render(<MemoryRouter><Markdown text={text} /></MemoryRouter>)

describe('Markdown', () => {
  it('rend paragraphes, gras et liens internes', () => {
    renderMd('La mairie ouvre **le samedi**.\n\nVoir [la page contact](/mairie/contact).')
    expect(screen.getByText('le samedi').tagName).toBe('STRONG')
    expect(screen.getByRole('link', { name: 'la page contact' })).toHaveAttribute('href', '/mairie/contact')
  })

  it('transforme les chemins nus en liens (sources citées)', () => {
    renderMd('Source : /sport/piscine')
    expect(screen.getByRole('link', { name: '/sport/piscine' })).toHaveAttribute('href', '/sport/piscine')
  })

  it('ouvre les liens externes dans un nouvel onglet et neutralise javascript:', () => {
    renderMd('[ANTS](https://ants.gouv.fr) et [piège](javascript:alert(1))')
    const ext = screen.getByRole('link', { name: 'ANTS' })
    expect(ext).toHaveAttribute('target', '_blank')
    expect(ext).toHaveAttribute('rel', 'noopener noreferrer')
    expect(screen.queryByRole('link', { name: 'piège' })).toBeNull()
  })

  it('rend les listes et n’interprète jamais le HTML', () => {
    const { container } = renderMd('- un\n- deux\n\n<img src=x onerror=alert(1)>')
    expect(screen.getAllByRole('listitem')).toHaveLength(2)
    expect(container.querySelector('img')).toBeNull()
    expect(container.textContent).toContain('<img src=x onerror=alert(1)>')
  })

  it('sépare une liste qui suit une phrase sans ligne vide (« Sources : »)', () => {
    const { container } = renderMd('Ouvert de 9h à 12h.\n\nSources :\n- [Horaires d’accueil](/mairie/contact) (mise à jour 2026)')
    expect(container.querySelectorAll('p')).toHaveLength(2)
    expect(screen.getByRole('listitem')).toHaveTextContent('Horaires d’accueil')
  })

  it('ne traite pas « //hote » ni « /\\hote » comme des liens internes', () => {
    renderMd('[connexion](//evil.example/login) et [autre](/\\evil.example)')
    expect(screen.queryByRole('link', { name: 'connexion' })).toBeNull()
    expect(screen.queryByRole('link', { name: 'autre' })).toBeNull()
  })
})
