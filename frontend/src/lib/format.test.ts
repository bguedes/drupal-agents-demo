import { describe, expect, it } from 'vitest'
import { dateBadge, formatLongDate } from './format'

describe('formatLongDate', () => {
  it('formate en français avec « 1er »', () => {
    expect(formatLongDate('2026-12-01')).toBe('1er décembre 2026')
    expect(formatLongDate('2026-12-08')).toBe('8 décembre 2026')
  })
  it('renvoie la valeur brute si elle est illisible', () => {
    expect(formatLongDate('bientôt')).toBe('bientôt')
  })
})

describe('dateBadge', () => {
  it('donne le jour sur deux chiffres et le mois abrégé en capitales', () => {
    expect(dateBadge('2027-01-09')).toEqual({ day: '09', month: 'JANV.' })
  })
  it('reste vide pour une date illisible', () => {
    expect(dateBadge('')).toEqual({ day: '', month: '' })
  })
})
