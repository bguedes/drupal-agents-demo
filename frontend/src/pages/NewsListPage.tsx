import { useSearchParams } from 'react-router-dom'
import { getArticles } from '../api/site'
import { NewsCard } from '../components/ui/NewsCard'
import { PageHeader } from '../components/ui/PageHeader'
import { ErrorMessage, Loader } from '../components/ui/Status'
import { useApi } from '../hooks/useApi'
import { usePageTitle } from '../hooks/usePageTitle'

const PAGE_SIZE = 9

export function NewsListPage() {
  usePageTitle('Actualités')
  const [params, setParams] = useSearchParams()
  const page = Math.max(1, Number.parseInt(params.get('page') ?? '1', 10) || 1)
  const news = useApi((signal) => getArticles(PAGE_SIZE, (page - 1) * PAGE_SIZE, signal), [page])
  const pages = news.status === 'success' ? Math.max(1, Math.ceil(news.data.total / PAGE_SIZE)) : 1

  return (
    <>
      <PageHeader title="Actualités" crumbs={[{ label: 'Actualités' }]} />
      <div className="container section-pad">
        {news.status === 'loading' && <Loader />}
        {news.status === 'error' && <ErrorMessage error={news.error} />}
        {news.status === 'success' && (
          <>
            <div className="news-list">{news.data.items.map((item) => <NewsCard key={item.nid} item={item} />)}</div>
            {pages > 1 && (
              <nav className="pager" aria-label="Pagination">
                {Array.from({ length: pages }, (_, i) => i + 1).map((p) => (
                  <button key={p} type="button" aria-current={p === page ? 'page' : undefined}
                    onClick={() => setParams(p === 1 ? {} : { page: String(p) })}>{p}</button>
                ))}
              </nav>
            )}
          </>
        )}
      </div>
    </>
  )
}
