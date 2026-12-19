import { Link } from 'react-router-dom'
import type { Teaser } from '../../api/types'
import { NewsCard } from '../ui/NewsCard'
import { SectionTitle } from '../ui/SectionTitle'

export function NewsSection({ items }: { items: readonly Teaser[] }) {
  return (
    <section className="news" aria-labelledby="news-title">
      <div className="container">
        <SectionTitle id="news-title" kicker="Restez informés" title="Actualités"
          action={<Link className="btn" to="/actualites">Toutes les actualités</Link>} />
        <div className="news__grid">
          {items.map((item, i) => <NewsCard key={item.nid} item={item} featured={i === 0} />)}
        </div>
      </div>
    </section>
  )
}
