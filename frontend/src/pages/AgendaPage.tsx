import { getEvents } from '../api/site'
import { EventCard } from '../components/ui/EventCard'
import { PageHeader } from '../components/ui/PageHeader'
import { ErrorMessage, Loader } from '../components/ui/Status'
import { useApi } from '../hooks/useApi'
import { usePageTitle } from '../hooks/usePageTitle'

const MAX_EVENTS = 50 // limite de l'API ; l'agenda d'une ville tient largement dans une page

/** Agenda complet : tous les événements à venir ou en cours. */
export function AgendaPage() {
  usePageTitle('Agenda')
  const events = useApi((signal) => getEvents(MAX_EVENTS, 0, signal))
  return (
    <>
      <PageHeader title="Agenda" kicker="Sortir à Valmont" crumbs={[{ label: 'Agenda' }]} />
      <section className="events events--page" aria-label="Événements à venir">
        <div className="container">
          {events.status === 'loading' && <Loader label="Chargement de l'agenda…" />}
          {events.status === 'error' && <ErrorMessage error={events.error} />}
          {events.status === 'success' && (events.data.items.length === 0
            ? <p className="events__empty">Aucun événement à venir pour le moment.</p>
            : <ul className="events__grid">{events.data.items.map((e) => <EventCard key={e.nid} event={e} />)}</ul>)}
        </div>
      </section>
    </>
  )
}
