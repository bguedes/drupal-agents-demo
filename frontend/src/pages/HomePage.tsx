import { getArticles, getDemarches } from '../api/site'
import { DemarchesSection } from '../components/home/DemarchesSection'
import { EventsSection } from '../components/home/EventsSection'
import { Hero } from '../components/home/Hero'
import { MagazineSection } from '../components/home/MagazineSection'
import { NewsSection } from '../components/home/NewsSection'
import { QuickLinks } from '../components/home/QuickLinks'
import { ErrorMessage, Loader } from '../components/ui/Status'
import { useApi } from '../hooks/useApi'
import { usePageTitle } from '../hooks/usePageTitle'

const HERO_COUNT = 3
const NEWS_COUNT = 5

export function HomePage() {
  usePageTitle(null)
  const news = useApi((signal) => getArticles(HERO_COUNT + NEWS_COUNT, 0, signal))
  const demarches = useApi((signal) => getDemarches(signal))
  const articles = news.status === 'success' ? news.data.items : []

  return (
    <>
      <h1 className="sr-only">Ville de Valmont-sur-Seine</h1>
      <Hero items={articles.slice(0, HERO_COUNT)} />
      <QuickLinks />
      {news.status === 'error' ? (
        <div className="container section-pad"><ErrorMessage error={news.error} /></div>
      ) : news.status === 'loading' ? (
        <div className="container section-pad"><Loader label="Chargement des actualités…" /></div>
      ) : (
        <NewsSection items={articles.slice(HERO_COUNT, HERO_COUNT + NEWS_COUNT)} />
      )}
      <EventsSection />
      <DemarchesSection items={demarches.status === 'success' ? demarches.data : []} />
      <MagazineSection />
    </>
  )
}
