import { Link } from 'react-router-dom'
import { SITE_NAME } from '../../data/site'

export function Logo() {
  return (
    <Link className="logo" to="/" aria-label={`Accueil ${SITE_NAME}`}>
      <svg className="logo__mark" viewBox="0 0 52 52" aria-hidden="true">
        <circle cx="26" cy="26" r="25" fill="#00c1e0" />
        <path d="M10 33h32" stroke="#030c36" strokeWidth="2.5" />
        <path d="M14 33V22l6-5 6 5v11M26 33V15l6-5 6 5v18" fill="none" stroke="#030c36" strokeWidth="2.5" strokeLinejoin="round" />
        <path d="M9 39c4-3 7-3 11 0s7 3 11 0 7-3 11 0" fill="none" stroke="#fff" strokeWidth="2.5" strokeLinecap="round" />
      </svg>
      <span className="logo__txt"><small>Ville de</small><b>{SITE_NAME}</b></span>
    </Link>
  )
}
