const MONTHS_SHORT = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.']

function parseIsoDate(iso: string): Date | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso)
  if (!match) return null
  const [, y, m, d] = match
  return new Date(Number(y), Number(m) - 1, Number(d))
}

/** « 2026-12-01 » -> « 1er décembre 2026 » */
export function formatLongDate(iso: string): string {
  const date = parseIsoDate(iso)
  if (!date) return iso
  const day = date.getDate() === 1 ? '1er' : String(date.getDate())
  const month = date.toLocaleDateString('fr-FR', { month: 'long' })
  return `${day} ${month} ${date.getFullYear()}`
}

/** Période d'un événement : « 20 décembre 2026 » ou « du 1er février 2027 au 28 février 2027 » */
export function formatDateSpan(start: string, end: string | null): string {
  if (!end || end === start) return formatLongDate(start)
  return `du ${formatLongDate(start)} au ${formatLongDate(end)}`
}

/** « 2026-12-20 » -> { day: '20', month: 'DÉC.' } pour les vignettes de l'agenda */
export function dateBadge(iso: string): { day: string; month: string } {
  const date = parseIsoDate(iso)
  if (!date) return { day: '', month: '' }
  return { day: String(date.getDate()).padStart(2, '0'), month: MONTHS_SHORT[date.getMonth()].toUpperCase() }
}
