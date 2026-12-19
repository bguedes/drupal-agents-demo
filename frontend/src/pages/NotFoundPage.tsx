import { Link } from 'react-router-dom'
import { PageHeader } from '../components/ui/PageHeader'
import { usePageTitle } from '../hooks/usePageTitle'

export function NotFoundPage() {
  usePageTitle('Page introuvable')
  return (
    <>
      <PageHeader title="Page introuvable" crumbs={[{ label: 'Page introuvable' }]} />
      <div className="container section-pad">
        <p>Cette page n'existe pas ou a été déplacée.</p>
        <p><Link className="btn" to="/">Retour à l'accueil</Link></p>
      </div>
    </>
  )
}
