import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react'
import { askAssistant, sendFeedback } from '../../api/site'
import type { ChatStep } from '../../api/types'

export type Feedback = 'up' | 'down'

export interface ChatMessage {
  id: number
  role: 'user' | 'assistant' | 'error'
  text: string
  traceId?: string | null // trace Langfuse de la réponse, pour le retour 👍 / 👎
  feedback?: Feedback
}

const DEFAULT_STATUS = "L'assistant consulte le site…"
// Étape en cours, en langage usager (les noms d'outils restent dans la trace technique)
const TOOL_STATUS: Record<string, string> = {
  search_site: 'Recherche dans les pages du site…',
  get_opening_hours: 'Consultation des horaires des services…',
  get_agenda: "Consultation de l'agenda…",
  query_content: 'Parcours de la liste des contenus…',
  create_request: 'Enregistrement de votre demande…',
  get_request_status: 'Recherche de votre demande…',
}

/** Libellé affiché pendant la réponse ; null = garder le libellé précédent. */
export function statusFor(step: ChatStep): string | null {
  if (step.type === 'tool_call') return TOOL_STATUS[step.name] ?? DEFAULT_STATUS
  if (step.type === 'tool_result') return 'Rédaction de la réponse…'
  return null
}

interface AssistantValue {
  isOpen: boolean
  isPending: boolean
  /** Étape en cours pendant une réponse (flux SSE), null sinon. */
  status: string | null
  messages: readonly ChatMessage[]
  open: () => void
  close: () => void
  /** Renvoie false si la question n'a pas été prise en compte (vide, ou réponse déjà en cours). */
  ask: (question: string) => boolean
  reset: () => void
  giveFeedback: (messageId: number, feedback: Feedback) => void
}

const AssistantCtx = createContext<AssistantValue | null>(null)
const THREAD_KEY = 'valmont.assistant.thread'

function readThread(): string | null {
  try {
    return sessionStorage.getItem(THREAD_KEY)
  } catch {
    return null // stockage désactivé (navigation privée stricte) : conversation sans mémoire
  }
}

function writeThread(id: string | null): void {
  try {
    if (id) sessionStorage.setItem(THREAD_KEY, id)
    else sessionStorage.removeItem(THREAD_KEY)
  } catch {
    // idem : on continue sans persister
  }
}

export function AssistantProvider({ children }: { children: ReactNode }) {
  const [isOpen, setOpen] = useState(false)
  const [isPending, setPending] = useState(false)
  const [status, setStatus] = useState<string | null>(null)
  const [messages, setMessages] = useState<readonly ChatMessage[]>([])
  const nextId = useRef(1)
  const threadId = useRef<string | null>(readThread())
  const pendingRef = useRef(false) // garde synchrone (l'état React n'est à jour qu'au rendu suivant)
  const generation = useRef(0) // incrémenté par reset() : les réponses d'une conversation effacée sont ignorées
  const inflight = useRef<AbortController | null>(null)

  const push = useCallback((role: ChatMessage['role'], text: string, traceId?: string | null) => {
    const message: ChatMessage = { id: nextId.current++, role, text, ...(traceId ? { traceId } : {}) }
    setMessages((prev) => [...prev, message])
  }, [])

  const ask = useCallback((question: string): boolean => {
    const trimmed = question.trim()
    if (!trimmed || pendingRef.current) return false
    const gen = generation.current
    const controller = new AbortController()
    inflight.current = controller
    pendingRef.current = true
    setPending(true)
    setStatus(DEFAULT_STATUS)
    setOpen(true)
    push('user', trimmed)
    const onStep = (step: ChatStep) => {
      const label = statusFor(step)
      if (label && gen === generation.current) setStatus(label)
    }
    askAssistant(trimmed, threadId.current, { signal: controller.signal, onStep })
      .then((reply) => {
        if (gen !== generation.current) return
        threadId.current = reply.thread_id
        writeThread(reply.thread_id)
        push('assistant', reply.answer, reply.trace_id)
      })
      .catch((error: unknown) => {
        if (gen !== generation.current || controller.signal.aborted) return
        push('error', error instanceof Error ? error.message : 'Une erreur est survenue.')
      })
      .finally(() => {
        if (gen !== generation.current) return
        pendingRef.current = false
        setPending(false)
        setStatus(null)
        inflight.current = null
      })
    return true
  }, [push])

  const giveFeedback = useCallback((messageId: number, feedback: Feedback) => {
    const target = messages.find((m) => m.id === messageId)
    if (!target?.traceId || target.feedback) return
    setMessages((prev) => prev.map((m) => (m.id === messageId ? { ...m, feedback } : m)))
    // Le retour est facultatif : une erreur d'envoi ne gêne pas l'usager
    sendFeedback(target.traceId, feedback === 'up').catch(() => undefined)
  }, [messages])

  const reset = useCallback(() => {
    generation.current += 1
    inflight.current?.abort()
    inflight.current = null
    pendingRef.current = false
    setPending(false)
    setStatus(null)
    threadId.current = null
    writeThread(null)
    setMessages([])
  }, [])

  const value = useMemo<AssistantValue>(() => ({
    isOpen, isPending, status, messages, ask, reset, giveFeedback,
    open: () => setOpen(true),
    close: () => setOpen(false),
  }), [isOpen, isPending, status, messages, ask, reset, giveFeedback])

  return <AssistantCtx.Provider value={value}>{children}</AssistantCtx.Provider>
}

export function useAssistant(): AssistantValue {
  const ctx = useContext(AssistantCtx)
  if (!ctx) throw new Error('useAssistant doit être utilisé dans <AssistantProvider>.')
  return ctx
}
