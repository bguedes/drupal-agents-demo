import { Link } from 'react-router-dom'
import type { EventTeaser } from '../../api/types'
import { dateBadge, formatDateSpan } from '../../lib/format'
import { Icon } from './Icon'
import { Illustration } from './Illustration'

// Motifs d'illustration disponibles, choisis selon la catégorie saisie dans Drupal
const MOTIF_BY_CATEGORY: Record<string, string> = {
  'Vie municipale': 'Vie municipale',
  'Démocratie locale': 'Démocratie locale',
  Solidarité: 'Solidarité',
  Lecture: 'Enfance',
}
const DEFAULT_MOTIF = 'Sortir'

/** Vignette d'agenda (type Drupal « evenement ») : date en pastille, catégorie, titre cliquable et lieu. */
export function EventCard({ event }: { event: EventTeaser }) {
  const badge = dateBadge(event.date_start)
  const multiDay = Boolean(event.date_end && event.date_end !== event.date_start)
  return (
    <li className="event">
      <div className="event__img">
        <Illustration category={MOTIF_BY_CATEGORY[event.category] ?? DEFAULT_MOTIF} seed={event.nid} />
        <time className="event__date" dateTime={event.date_start}><b>{badge.day}</b><small>{badge.month}</small></time>
      </div>
      <div className="event__body">
        <p className="event__cat">{event.category}</p>
        <h3><Link to={event.alias} className="event__link">{event.title}</Link></h3>
        {multiDay && <p className="event__span">{formatDateSpan(event.date_start, event.date_end)}</p>}
        {event.place && <p className="event__place"><Icon name="pin" size={16} />{event.place}</p>}
      </div>
    </li>
  )
}
