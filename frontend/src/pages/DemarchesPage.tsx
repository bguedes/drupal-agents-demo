import { Link } from 'react-router-dom'
import { getDemarches } from '../api/site'
import { PageHeader } from '../components/ui/PageHeader'
import { ErrorMessage, Loader } from '../components/ui/Status'
import { useApi } from '../hooks/useApi'
import { usePageTitle } from '../hooks/usePageTitle'

export function DemarchesPage() {
  usePageTitle('Démarches')
  const demarches = useApi((signal) => getDemarches(signal))
  return (
    <>
      <PageHeader title="Vos démarches" crumbs={[{ label: 'Démarches' }]} />
      <div className="container section-pad">
        {demarches.status === 'loading' && <Loader />}
        {demarches.status === 'error' && <ErrorMessage error={demarches.error} />}
        {demarches.status === 'success' && (
          <ul className="demarches__list demarches__list--page">
            {demarches.data.map((d) => (
              <li key={d.nid}>
                <Link className="demarche" to={d.alias}><span>{d.title}{d.excerpt && <small>{d.excerpt}</small>}</span></Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </>
  )
}
