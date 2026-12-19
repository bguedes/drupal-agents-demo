import { useId, useState, type FormEvent } from 'react'
import { MAX_QUESTION_CHARS } from '../../api/site'
import { useAssistant } from './AssistantContext'

interface Props {
  placeholder?: string
  autoFocus?: boolean
}

export function QuestionForm({ placeholder = 'Ex. : quels sont les horaires de la mairie ?', autoFocus = false }: Props) {
  const { ask, isPending } = useAssistant()
  const [question, setQuestion] = useState('')
  const inputId = useId()

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (ask(question)) setQuestion('') // on garde le texte si la question n'a pas été prise en compte
  }

  return (
    <form className="ask-form" onSubmit={submit}>
      <label className="sr-only" htmlFor={inputId}>Votre question</label>
      <input id={inputId} type="text" value={question} maxLength={MAX_QUESTION_CHARS} placeholder={placeholder}
        autoFocus={autoFocus} autoComplete="off" onChange={(e) => setQuestion(e.target.value)} />
      <button type="submit" disabled={isPending || !question.trim()}>Envoyer</button>
    </form>
  )
}
