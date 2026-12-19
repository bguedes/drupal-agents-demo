import { useLocation } from 'react-router-dom'
import { getContent } from '../api/site'
import { ApiError } from '../api/client'
import type { ContentDetail } from '../api/types'
import { useAssistant } from '../components/assistant/AssistantContext'
import { PageHeader } from '../components/ui/PageHeader'
import { ErrorMessage, Loader } from '../components/ui/Status'
import { useApi } from '../hooks/useApi'
import { usePageTitle } from '../hooks/usePageTitle'
import { formatDateSpan, formatLongDate } from '../lib/format'
import { sanitizeDrupalHtml } from '../lib/sanitize'
import { NotFoundPage } from './NotFoundPage'

const BUNDLE_LABELS: Record<ContentDetail['bundle'], { label: string; to?: string }> = {
  article: { label: 'Actualités', to: '/actualites' },
  page: { label: 'Démarches', to: '/demarches' },
  faq: { label: 'Questions fréquentes' },
  evenement: { label: 'Agenda', to: '/agenda' },
  publication: { label: 'Le magazine' },
}

/** Affiche n'importe quel contenu Drupal à partir de son alias d'URL (route attrape-tout). */
export function ContentPage() {
  const { pathname } = useLocation()
  const node = useApi((signal) => getContent(pathname, signal), [pathname])
  usePageTitle(node.status === 'success' ? node.data.title : null)

  if (node.status === 'loading') return <div className="container section-pad"><Loader /></div>
  if (node.status === 'error') {
    if (node.error instanceof ApiError && (node.error.status === 404 || node.error.status === 422)) return <NotFoundPage />
    return <div className="container section-pad"><ErrorMessage error={node.error} /></div>
  }
  return <ContentView node={node.data} />
}

function ContentView({ node }: { node: ContentDetail }) {
  const { ask, isPending } = useAssistant()
  const parent = BUNDLE_LABELS[node.bundle]
  return (
    <>
      <PageHeader title={node.title} kicker={node.category} crumbs={[parent, { label: node.title }]} />
      <div className="container content-layout section-pad">
        <article className="content">
          <p className="content__meta">Mis à jour le <time dateTime={node.changed}>{formatLongDate(node.changed)}</time></p>
          <div className="content__body" dangerouslySetInnerHTML={{ __html: sanitizeDrupalHtml(node.body_html) }} />
        </article>
        <aside className="content__aside">
          {node.date_start && (
            <div className="infobox"><h2>Quand ?</h2><p><time dateTime={node.date_start}>{formatDateSpan(node.date_start, node.date_end)}</time></p></div>
          )}
          {node.place && <div className="infobox"><h2>Où ?</h2><p>{node.place}</p></div>}
          {node.issue_number !== null && (
            <div className="infobox">
              <h2>Numéro {node.issue_number}</h2>
              <p>{node.period}{node.published && <><br />Paru le {formatLongDate(node.published)}</>}</p>
            </div>
          )}
          {node.service && <div className="infobox"><h2>Service</h2><p>{node.service}</p></div>}
          {node.horaires && <div className="infobox"><h2>Horaires</h2><p>{node.horaires}</p></div>}
          <div className="infobox infobox--dark">
            <h2>Une question sur cette page ?</h2>
            <button type="button" className="btn btn--cyan btn--small" disabled={isPending} onClick={() => ask(`J'ai une question sur « ${node.title} » : qu'est-ce que je dois savoir ?`)}>
              Demander à l'assistant
            </button>
          </div>
        </aside>
      </div>
    </>
  )
}
