import { Link } from 'react-router-dom'
import type { Teaser } from '../../api/types'
import { formatLongDate } from '../../lib/format'
import { Illustration } from './Illustration'

export function NewsCard({ item, featured = false }: { item: Teaser; featured?: boolean }) {
  return (
    <Link className={`card${featured ? ' card--featured' : ''}`} to={item.alias}>
      <div className="card__img">
        <Illustration category={item.category} seed={item.nid} />
        <span className="card__cat">{item.category}</span>
      </div>
      <div className="card__body">
        <p className="card__date"><time dateTime={item.changed}>{formatLongDate(item.changed)}</time></p>
        <h3>{item.title}</h3>
        {item.excerpt && <p>{item.excerpt}</p>}
      </div>
    </Link>
  )
}
