import { Link } from 'react-router-dom'
import type { Teaser } from '../../api/types'
import { ASSISTANT_EXAMPLES } from '../../data/site'
import { useAssistant } from '../assistant/AssistantContext'
import { QuestionForm } from '../assistant/QuestionForm'
import { SectionTitle } from '../ui/SectionTitle'

const HOME_DEMARCHES = 8

export function DemarchesSection({ items }: { items: readonly Teaser[] }) {
  const { ask, isPending } = useAssistant()
  return (
    <section className="demarches" aria-labelledby="dem-title">
      <div className="container">
        <SectionTitle id="dem-title" kicker="En ligne ou en mairie" title="Vos démarches"
          action={<Link className="btn" to="/demarches">Toutes les démarches</Link>} />
        <div className="demarches__wrap">
          <ul className="demarches__list">
            {items.slice(0, HOME_DEMARCHES).map((d) => (
              <li key={d.nid}><Link className="demarche" to={d.alias}>{d.title}</Link></li>
            ))}
          </ul>
          <div className="assist">
            <h3>Une question&nbsp;?<br />Demandez à l'assistant</h3>
            <p>Il répond à partir des pages du site, cite ses sources et peut enregistrer un signalement pour vous.</p>
            <QuestionForm />
            <div className="assist__chips">
              {ASSISTANT_EXAMPLES.map((q) => <button key={q} type="button" disabled={isPending} onClick={() => ask(q)}>{q}</button>)}
            </div>
            <p className="assist__note">Assistant automatisé : vérifiez les informations importantes auprès des services.</p>
          </div>
        </div>
      </div>
    </section>
  )
}
