import { Link } from 'react-router-dom'
import { QUICK_LINKS } from '../../data/site'
import { Icon } from '../ui/Icon'

export function QuickLinks() {
  return (
    <section className="quick" aria-labelledby="quick-title">
      <div className="container">
        <div className="quick__panel">
          <h2 className="quick__title" id="quick-title">Accès<br />rapides</h2>
          {QUICK_LINKS.map((q) => (
            <Link key={q.to} className="quick__item" to={q.to}>
              <span className="quick__ico"><Icon name={q.icon} size={36} strokeWidth={1.4} /></span>
              <span className="quick__label">{q.label}</span>
            </Link>
          ))}
        </div>
      </div>
    </section>
  )
}
