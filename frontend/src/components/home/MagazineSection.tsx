import { Link } from 'react-router-dom'
import { getPublications } from '../../api/site'
import type { Publication } from '../../api/types'
import { useApi } from '../../hooks/useApi'
import { SectionTitle } from '../ui/SectionTitle'
import { ErrorMessage, Loader } from '../ui/Status'

/** Magazine municipal : dernier numéro paru (type Drupal « publication », via l'API). */
export function MagazineSection() {
  const latest = useApi((signal) => getPublications(1, signal))
  return (
    <section className="alire" aria-labelledby="alire-title">
      <div className="container">
        <SectionTitle id="alire-title" kicker="Le magazine" title="À lire" />
        {latest.status === 'loading' && <Loader label="Chargement du magazine…" />}
        {latest.status === 'error' && <ErrorMessage error={latest.error} />}
        {latest.status === 'success' && (latest.data.length === 0
          ? <p>Aucun numéro du magazine n'est encore paru.</p>
          : <MagazineIssue issue={latest.data[0]} />)}
      </div>
    </section>
  )
}

function MagazineIssue({ issue }: { issue: Publication }) {
  return (
    <div className="alire__wrap">
      <div className="mag"><MagazineCover issue={issue} /></div>
      <div>
        {issue.period && <p className="alire__meta">{issue.period}</p>}
        <h3>{issue.title}</h3>
        <p>{issue.excerpt}</p>
        <Link className="btn" to={issue.alias}>Lire le sommaire</Link>
      </div>
    </div>
  )
}

/** Couverture dessinée aux couleurs de la ville (en attendant un champ image dans Drupal). */
function MagazineCover({ issue }: { issue: Publication }) {
  return (
    <svg viewBox="0 0 300 400" role="img" aria-label={`Couverture de ${issue.title}`}>
      <rect width="300" height="400" fill="#030c36" /><rect y="120" width="300" height="200" fill="#87becb" />
      <path d="M0 260 Q75 230 150 260 T300 260 V320 H0Z" fill="#00c1e0" />
      <text x="20" y="62" fontFamily="Bebas Neue, Impact" fontSize="54" fill="#fff">VALMONT</text>
      {issue.number !== null && (
        <text x="20" y="96" fontFamily="Barlow Condensed, Impact" fontWeight="700" fontSize="20" fill="#00c1e0" letterSpacing="3">{`LE MAG · N°${issue.number}`}</text>
      )}
      <text x="20" y="372" fontFamily="Barlow Condensed, Impact" fontWeight="700" fontSize="19" fill="#fff" letterSpacing="1">{issue.period.toUpperCase()}</text>
    </svg>
  )
}
