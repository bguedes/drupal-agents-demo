// Lecture d'un flux Server-Sent Events envoyé en réponse à un POST (EventSource ne sait faire que des GET).

export interface SseEvent {
  event: string
  data: unknown
}

/** Découpe un bloc « event: …\ndata: … » ; les commentaires (« : ping ») et blocs incomplets sont ignorés. */
export function parseSseBlock(block: string): SseEvent | null {
  let event = 'message'
  const data: string[] = []
  for (const line of block.split('\n')) {
    if (line.startsWith(':')) continue
    const sep = line.indexOf(':')
    if (sep < 0) continue
    const field = line.slice(0, sep)
    const value = line.slice(sep + 1).replace(/^ /, '')
    if (field === 'event') event = value
    else if (field === 'data') data.push(value)
  }
  if (data.length === 0) return null
  try {
    return { event, data: JSON.parse(data.join('\n')) }
  } catch {
    return null // donnée illisible : on l'ignore plutôt que d'interrompre la conversation
  }
}

/** Lit le flux jusqu'au bout et appelle onEvent pour chaque événement complet. */
export async function readSse(stream: ReadableStream<Uint8Array>, onEvent: (e: SseEvent) => void): Promise<void> {
  const reader = stream.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    buffer += decoder.decode(value, { stream: !done }).replace(/\r\n/g, '\n')
    let cut = buffer.indexOf('\n\n')
    while (cut >= 0) {
      const parsed = parseSseBlock(buffer.slice(0, cut))
      if (parsed) onEvent(parsed)
      buffer = buffer.slice(cut + 2)
      cut = buffer.indexOf('\n\n')
    }
    if (done) break
  }
  const last = parseSseBlock(buffer)
  if (last) onEvent(last)
}
