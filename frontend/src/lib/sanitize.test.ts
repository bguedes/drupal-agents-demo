import { describe, expect, it } from 'vitest'
import { sanitizeDrupalHtml } from './sanitize'

describe('sanitizeDrupalHtml', () => {
  it('garde le balisage éditorial', () => {
    expect(sanitizeDrupalHtml('<h2>Titre</h2><p>Un <strong>texte</strong></p>')).toBe('<h2>Titre</h2><p>Un <strong>texte</strong></p>')
  })
  it('retire scripts, gestionnaires d’événements et liens javascript:', () => {
    const out = sanitizeDrupalHtml('<p onclick="x()">a</p><script>alert(1)</script><img src=x onerror=alert(1)><a href="javascript:alert(1)">b</a>')
    expect(out).not.toMatch(/script|onclick|onerror|javascript|<img/i)
    expect(out).toContain('<p>a</p>')
  })
})
