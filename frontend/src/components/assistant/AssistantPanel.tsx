import { useEffect, useRef } from 'react'
import { ASSISTANT_EXAMPLES } from '../../data/site'
import { Markdown } from '../../lib/markdown'
import { Icon } from '../ui/Icon'
import { type ChatMessage, type Feedback, useAssistant } from './AssistantContext'
import { QuestionForm } from './QuestionForm'

/** Panneau de conversation, ouvert depuis le bouton flottant ou le bloc « Demandez à l'assistant ». */
export function AssistantPanel() {
  const { isOpen, isPending, status, messages, close, ask, reset, giveFeedback } = useAssistant()
  const listRef = useRef<HTMLDivElement>(null)
  const opener = useRef<HTMLElement | null>(null)
  const wasOpen = useRef(false)

  useEffect(() => {
    if (isOpen) {
      wasOpen.current = true
      opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
      return
    }
    if (!wasOpen.current) return // premier rendu : rien à restaurer
    wasOpen.current = false
    // À la fermeture : retour du focus sur le déclencheur s'il existe encore, sinon sur le bouton flottant
    const target = opener.current?.isConnected ? opener.current : document.querySelector<HTMLElement>('.chat-fab')
    target?.focus()
    opener.current = null
  }, [isOpen])

  useEffect(() => {
    listRef.current?.scrollTo?.({ top: listRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages, isPending])

  useEffect(() => {
    if (!isOpen) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [isOpen, close])

  if (!isOpen) return null

  return (
    <aside className="chat" role="dialog" aria-modal="false" aria-labelledby="chat-title">
      <header className="chat__head">
        <h2 id="chat-title">Assistant de la ville</h2>
        {messages.length > 0 && <button type="button" className="chat__reset" onClick={reset}>Recommencer</button>}
        <button type="button" className="chat__close" onClick={close} aria-label="Fermer l'assistant"><Icon name="close" size={20} /></button>
      </header>
      <div className="chat__list" ref={listRef} aria-live="polite">
        {messages.length === 0 && (
          <div className="chat__empty">
            <p>Bonjour ! Je réponds à partir des pages du site et je peux enregistrer un signalement pour vous.</p>
            <ul>
              {ASSISTANT_EXAMPLES.map((q) => (
                <li key={q}><button type="button" disabled={isPending} onClick={() => ask(q)}>{q}</button></li>
              ))}
            </ul>
          </div>
        )}
        {messages.map((m) => (
          <div key={m.id} className={`bubble bubble--${m.role}`}>
            {m.role === 'assistant' ? <Markdown text={m.text} /> : <p>{m.text}</p>}
            {m.role === 'assistant' && m.traceId && <FeedbackButtons message={m} onChoose={(f) => giveFeedback(m.id, f)} />}
          </div>
        ))}
        {isPending && <div className="bubble bubble--assistant bubble--pending" role="status">{status}</div>}
      </div>
      <div className="chat__foot">
        <QuestionForm autoFocus />
        <p className="chat__note">Assistant automatisé : vérifiez les informations importantes auprès des services.</p>
      </div>
    </aside>
  )
}

function FeedbackButtons({ message, onChoose }: { message: ChatMessage; onChoose: (f: Feedback) => void }) {
  if (message.feedback) return <p className="bubble__feedback">Merci pour votre retour.</p>
  return (
    <div className="bubble__feedback" role="group" aria-label="Cette réponse vous a-t-elle aidé ?">
      <span>Utile ?</span>
      <button type="button" onClick={() => onChoose('up')} aria-label="Réponse utile">👍</button>
      <button type="button" onClick={() => onChoose('down')} aria-label="Réponse pas utile">👎</button>
    </div>
  )
}

export function ChatFab() {
  const { isOpen, open } = useAssistant()
  if (isOpen) return null
  return (
    <button type="button" className="chat-fab" onClick={open} aria-label="Ouvrir l'assistant">
      <Icon name="chat" /><span>Une question ?</span>
    </button>
  )
}
