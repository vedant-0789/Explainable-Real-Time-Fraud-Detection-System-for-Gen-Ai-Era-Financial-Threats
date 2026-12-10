import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from './api'

export interface AsyncState<T> {
  data: T | null
  loading: boolean
  error: string | null
}

/** One fetching primitive, so every screen gets the same four states. */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[] = []): AsyncState<T> & {
  reload: () => void
} {
  const [state, setState] = useState<AsyncState<T>>({ data: null, loading: true, error: null })
  const [nonce, setNonce] = useState(0)
  const alive = useRef(true)

  useEffect(() => {
    alive.current = true
    setState((s) => ({ ...s, loading: true, error: null }))
    fn()
      .then((data) => alive.current && setState({ data, loading: false, error: null }))
      .catch((e: unknown) => {
        const msg =
          e instanceof ApiError
            ? `${e.message}${e.requestId ? ` (request ${e.requestId})` : ''}`
            : e instanceof Error
              ? e.message
              : 'Unknown error'
        if (alive.current) setState((s) => ({ ...s, loading: false, error: msg }))
      })
    return () => {
      alive.current = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce])

  return { ...state, reload: useCallback(() => setNonce((n) => n + 1), []) }
}

/** Polling for the live stream. Pauses when the tab is hidden, because a demo
 *  left open in a background tab should not keep hammering the API. */
export function usePoll(fn: () => void, ms: number, enabled = true): void {
  const ref = useRef(fn)
  ref.current = fn
  useEffect(() => {
    if (!enabled) return
    let id: number | undefined
    const tick = () => {
      if (!document.hidden) ref.current()
    }
    id = window.setInterval(tick, ms)
    return () => window.clearInterval(id)
  }, [ms, enabled])
}

export function useTheme(): ['light' | 'dark', () => void] {
  const [theme, setTheme] = useState<'light' | 'dark'>(() => {
    const saved = localStorage.getItem('aegisx.theme')
    if (saved === 'light' || saved === 'dark') return saved
    return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
  })
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('aegisx.theme', theme)
  }, [theme])
  return [theme, useCallback(() => setTheme((t) => (t === 'dark' ? 'light' : 'dark')), [])]
}

export function useReducedMotion(): boolean {
  const [r, setR] = useState(
    () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false,
  )
  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    const h = () => setR(mq.matches)
    mq.addEventListener('change', h)
    return () => mq.removeEventListener('change', h)
  }, [])
  return r
}
