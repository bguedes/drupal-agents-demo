import { Link } from 'react-router-dom'
import { CONTACT, FOOTER_LINKS } from '../../data/site'

export function Footer() {
  return (
    <footer className="footer">
      <svg className="footer__wave" viewBox="0 0 1600 70" preserveAspectRatio="none" aria-hidden="true">
        <path d="M0 40 C400 0 800 80 1200 30 S1500 20 1600 40 V70 H0Z" fill="#030c36" />
      </svg>
      <div className="container footer__top">
        <div>
          <h2 className="footer__title">Hôtel de ville</h2>
          <address>
            {CONTACT.address.map((l) => <span key={l}>{l}<br /></span>)}
            Tél. : <a href={`tel:${CONTACT.phone.replace(/\s/g, '')}`}>{CONTACT.phone}</a><br />
            {CONTACT.hours.map((l) => <span key={l}>{l}<br /></span>)}
          </address>
          <Link className="btn btn--cyan btn--small" to={CONTACT.contactPage}>Nous contacter</Link>
        </div>
        {FOOTER_LINKS.map((col) => (
          <div key={col.title}>
            <h2 className="footer__title">{col.title}</h2>
            <ul>{col.links.map((l) => <li key={l.to}><Link to={l.to}>{l.label}</Link></li>)}</ul>
          </div>
        ))}
        <div>
          <h2 className="footer__title">Lettre d'info</h2>
          <p>Recevez chaque mois l'essentiel de l'actualité de Valmont.</p>
          <span className="btn btn--light btn--small" aria-disabled="true">Bientôt disponible</span>
        </div>
      </div>
      <div className="container footer__bottom">
        <span>Mentions légales</span><span>Accessibilité : partiellement conforme</span><span>Données personnelles</span>
        <span className="footer__demo">Site de démonstration : ville et contenus fictifs</span>
      </div>
    </footer>
  )
}
