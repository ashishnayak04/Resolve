import { useCallback, useEffect, useState } from 'react'

export class ApiError extends Error {
  constructor(readonly status: number, message: string) { super(message); this.name = 'ApiError' }
}
export async function api<T>(path: string, options: { method?: string; body?: unknown; signal?: AbortSignal } = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch('/api' + path, {
      method: options.method ?? 'GET', credentials: 'same-origin', signal: options.signal,
      headers: options.body === undefined ? { Accept: 'application/json' } : { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'Could not reach Resolve. Check your connection and try again.')
  }
  if (response.status === 204) return undefined as T
  const payload: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    let message: unknown = payload && typeof payload === 'object' && 'detail' in payload ? payload.detail : null
    if (Array.isArray(message)) message = message.map(issue => issue?.msg).filter(Boolean).join('. ')
    if (typeof message !== 'string' || !message.trim()) message = 'The request could not be completed. Try again.'
    if (response.status === 401 && !path.startsWith('/auth/')) window.dispatchEvent(new Event('resolve:expired'))
    throw new ApiError(response.status, String(message))
  }
  return payload as T
}
export function useResource<T>(path: string | null) {
  const [record, setRecord] = useState<{ path: string; data?: T; error?: string } | null>(null)
  const [revision, setRevision] = useState(0)
  const reload = useCallback(() => { setRecord(previous => previous?.error ? null : previous); setRevision(v => v + 1) }, [])
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    api<T>(path, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setRecord({ path, data }) })
      .catch(error => { if (!controller.signal.aborted) setRecord({ path, error: errorMessage(error) }) })
    return () => controller.abort()
  }, [path, revision])
  const active = record?.path === path ? record : null
  return { data: active?.data, error: active?.error, pending: Boolean(path) && !active, reload }
}
export function errorMessage(error: unknown): string { return error instanceof Error ? error.message : 'Something went wrong. Try again.' }
