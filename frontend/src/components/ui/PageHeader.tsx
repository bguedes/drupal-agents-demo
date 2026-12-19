import { Link } from 'react-router-dom'

interface Crumb {
  label: string
  to?: string
}

export function PageHeader({ title, crumbs, kicker }: { title: string; crumbs: readonly Crumb[]; kicker?: string }) {
  return (
    <div className="page-header">
      <div className="container">
        <nav aria-label="Fil d'Ariane" className="breadcrumb">
          <ol>
            <li><Link to="/">Accueil</Link></li>
            {crumbs.map((c) => <li key={c.label}>{c.to ? <Link to={c.to}>{c.label}</Link> : <span aria-current="page">{c.label}</span>}</li>)}
          </ol>
        </nav>
        {kicker && <p className="page-header__kicker">{kicker}</p>}
        <h1>{title}</h1>
      </div>
    </div>
  )
}
