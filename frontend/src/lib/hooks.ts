import { useCallback, useEffect, useRef, useState } from 'react'
import type { RefObject } from 'react'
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

/**
 * Reveal elements as they scroll into view.
 *
 * Returns a ref to put on any container. Every descendant carrying `.reveal`
 * is observed and gets `.is-in` once it enters the viewport, then is
 * unobserved -- the effect fires once, because content that re-animates every
 * time you scroll past it is a toy, and this is a page people read.
 *
 * Does nothing at all when the user prefers reduced motion: the CSS already
 * leaves `.reveal` fully visible in that case, so skipping the observer is
 * safe and saves the work.
 */
export function useReveal<T extends HTMLElement = HTMLDivElement>(
  deps: readonly unknown[] = [],
): RefObject<T> {
  // `as` because React 18's RefObject<T> is not nullable in its types
  // while useRef(null) is: the DOM ref is genuinely null until mount.
  const ref = useRef<T>(null) as RefObject<T>
  const reduced = useReducedMotion()

  useEffect(() => {
    if (reduced) return
    const root = ref.current
    if (!root) return

    const nodes = Array.from(root.querySelectorAll<HTMLElement>('.reveal'))
    if (!nodes.length) return

    // No IntersectionObserver (old browser, some test environments): show
    // everything rather than leaving the page blank.
    if (typeof IntersectionObserver === 'undefined') {
      nodes.forEach((n) => n.classList.add('is-in'))
      return
    }

    // Anything already on screen at mount is shown immediately, with no
    // stagger. Animating content that is ALREADY in view just makes the page
    // feel slow to the person who came to read it.
    const vh = window.innerHeight || 0
    const deferred: HTMLElement[] = []
    for (const n of nodes) {
      if (n.getBoundingClientRect().top < vh * 0.9) n.classList.add('is-in')
      else deferred.push(n)
    }

    // Failsafe. Content hidden by CSS and shown by script is content that
    // disappears whenever the script does not run -- a thrown error, a
    // browser without IntersectionObserver, a bfcache restore that never
    // fires the callback. After a second and a half, show everything
    // regardless. A late animation is a blemish; a permanently blank page is
    // a broken one.
    const failsafe = window.setTimeout(() => {
      nodes.forEach((n) => n.classList.add('is-in'))
    }, 1500)

    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (!e.isIntersecting) continue
          const el = e.target as HTMLElement
          // Stagger within a group, capped so a long list never leaves the
          // reader waiting on an animation to finish.
          const i = Number(el.dataset.revealIndex ?? 0)
          el.style.transitionDelay = `${Math.min(i, 6) * 60}ms`
          el.classList.add('is-in')
          io.unobserve(el)
        }
      },
      { rootMargin: '0px 0px -8% 0px', threshold: 0.08 },
    )

    deferred.forEach((n) => io.observe(n))
    return () => { io.disconnect(); window.clearTimeout(failsafe) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reduced, ...deps])

  return ref
}
