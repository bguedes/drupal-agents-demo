import { useState } from 'react'
import { Link } from 'react-router-dom'
import { getAlerts } from '../../api/site'
import { useApi } from '../../hooks/useApi'

/** Bandeau d'alerte : actualités récentes étiquetées travaux, coupure, fermeture… (règle côté API). */
export function FlashInfo() {
  const alerts = useApi((signal) => getAlerts(signal))
  const [dismissed, setDismissed] = useState(false)
  if (dismissed || alerts.status !== 'success' || alerts.data.length === 0) return null

  return (
    <section className="flash" aria-label="Informations importantes">
      <div className="container flash__inner">
        <span className="flash__label">Info</span>
        <ul className="flash__list">
          {alerts.data.map((a) => (
            <li key={a.nid}><Link to={a.alias}><strong>{a.title}</strong></Link></li>
          ))}
        </ul>
        <button type="button" className="flash__close" aria-label="Masquer les informations" onClick={() => setDismissed(true)}>×</button>
      </div>
    </section>
  )
}
