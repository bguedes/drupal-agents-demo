import { Link } from 'react-router-dom'
import { getEvents } from '../../api/site'
import { useApi } from '../../hooks/useApi'
import { EventCard } from '../ui/EventCard'
import { SectionTitle } from '../ui/SectionTitle'
import { ErrorMessage, Loader } from '../ui/Status'

const HOME_EVENTS = 4

/** Agenda de l'accueil : prochains événements (type Drupal « evenement », via l'API). */
export function EventsSection() {
  const events = useApi((signal) => getEvents(HOME_EVENTS, 0, signal))
  return (
    <section className="events" aria-labelledby="events-title">
      <div className="container">
        <SectionTitle id="events-title" kicker="Sortir à Valmont" title="Agenda" light
          action={<Link className="btn btn--cyan" to="/agenda">Tout l'agenda</Link>} />
        {events.status === 'loading' && <Loader label="Chargement de l'agenda…" />}
        {events.status === 'error' && <ErrorMessage error={events.error} />}
        {events.status === 'success' && (events.data.items.length === 0
          ? <p className="events__empty">Aucun événement à venir pour le moment.</p>
          : <ul className="events__grid">{events.data.items.map((e) => <EventCard key={e.nid} event={e} />)}</ul>)}
      </div>
    </section>
  )
}
