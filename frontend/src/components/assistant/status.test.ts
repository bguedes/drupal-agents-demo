import { describe, expect, it } from 'vitest'
import { statusFor } from './AssistantContext'

describe('statusFor', () => {
  it('traduit les étapes des agents en libellés pour l’usager', () => {
    const call = (name: string) => ({ type: 'tool_call' as const, node: 'agent_info', name, args: {} })
    expect(statusFor(call('get_agenda'))).toBe("Consultation de l'agenda…")
    expect(statusFor(call('outil_inconnu'))).toBe("L'assistant consulte le site…")
    expect(statusFor({ type: 'tool_result', node: 'outils_info', name: 'search_site' })).toBe('Rédaction de la réponse…')
    expect(statusFor({ type: 'route', node: 'routeur', route: 'info' })).toBeNull()
    expect(statusFor({ type: 'guardrail', node: 'agent_info', name: 'liens_retires', details: [] })).toBeNull()
    expect(statusFor({ type: 'guardrail', node: 'routeur', name: 'routage_de_secours', details: 'règles' })).toBeNull()
  })
})
