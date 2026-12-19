import { useEffect, useState } from 'react'

export type ApiState<T> =
  | { status: 'loading'; data: null; error: null }
  | { status: 'success'; data: T; error: null }
  | { status: 'error'; data: null; error: Error }

/** Charge une ressource de l'API ; annule la requête si le composant est démonté ou si les clés changent. */
export function useApi<T>(load: (signal: AbortSignal) => Promise<T>, keys: readonly unknown[] = []): ApiState<T> {
  const [state, setState] = useState<ApiState<T>>({ status: 'loading', data: null, error: null })

  useEffect(() => {
    const controller = new AbortController()
    setState({ status: 'loading', data: null, error: null })
    load(controller.signal).then(
      (data) => !controller.signal.aborted && setState({ status: 'success', data, error: null }),
      (error: unknown) => {
        if (controller.signal.aborted) return
        setState({ status: 'error', data: null, error: error instanceof Error ? error : new Error(String(error)) })
      },
    )
    return () => controller.abort()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, keys)

  return state
}
