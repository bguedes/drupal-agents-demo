import { describe, expect, it } from 'vitest'
import { parseSseBlock, readSse, type SseEvent } from './sse'

function streamOf(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder()
  return new ReadableStream({
    start(controller) {
      chunks.forEach((c) => controller.enqueue(encoder.encode(c)))
      controller.close()
    },
  })
}

describe('flux SSE', () => {
  it('lit les événements même coupés entre deux paquets, et ignore les commentaires', async () => {
    const events: SseEvent[] = []
    await readSse(streamOf(['event: route\nda', 'ta: {"route":"info"}\n\n: ping\n\n', 'event: answer\r\ndata: {"answer":"é"}\r\n\r\n']),
      (e) => events.push(e))
    expect(events).toEqual([{ event: 'route', data: { route: 'info' } }, { event: 'answer', data: { answer: 'é' } }])
  })

  it('ignore une donnée illisible et accepte un dernier bloc sans ligne vide finale', async () => {
    expect(parseSseBlock('event: x\ndata: {pas du json')).toBeNull()
    expect(parseSseBlock(': ping')).toBeNull()
    const events: SseEvent[] = []
    await readSse(streamOf(['data: {"a":1}']), (e) => events.push(e))
    expect(events).toEqual([{ event: 'message', data: { a: 1 } }])
  })
})
