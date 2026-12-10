import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ApiError, api } from '../lib/api'

const DEMO = [
  { email: 'analyst@aegisx.demo', role: 'Analyst — can hold, release, comment' },
  { email: 'admin@aegisx.demo', role: 'Admin — can also block, escalate, read the audit log' },
]

export function Login() {
  const nav = useNavigate()
  const [email, setEmail] = useState('analyst@aegisx.demo')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await api.login(email.trim().toLowerCase(), password)
      nav('/console')
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 429
          ? 'Too many attempts. Wait a minute and try again.'
          : err instanceof Error
            ? err.message
            : 'Sign-in failed',
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-sm py-10">
      <h1 className="text-xl">Analyst sign in</h1>
      <p className="mt-1 text-xs text-ink-2">
        Real server-side authentication: bcrypt-hashed passwords, JWT, role checks on every
        state-changing endpoint, and per-IP plus per-account rate limiting.
      </p>

      <form onSubmit={submit} className="card mt-5 space-y-3 p-4">
        <div>
          <label htmlFor="email" className="label mb-1 block">
            Email
          </label>
          <input
            id="email"
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full rounded border border-border-strong bg-canvas px-2.5 py-1.5 text-sm"
          />
        </div>
        <div>
          <label htmlFor="password" className="label mb-1 block">
            Password
          </label>
          <input
            id="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full rounded border border-border-strong bg-canvas px-2.5 py-1.5 text-sm"
          />
        </div>
        {error && (
          <p role="alert" className="text-xs text-risk-critical">
            {error}
          </p>
        )}
        <button type="submit" className="btn-primary w-full" disabled={busy}>
          {busy ? 'Signing in…' : 'Sign in'}
        </button>
      </form>

      <div className="mt-4 rounded border border-border bg-surface-2 p-3 text-xs text-ink-2">
        <p className="mb-1 font-medium text-ink">Demo accounts</p>
        <ul className="space-y-1">
          {DEMO.map((d) => (
            <li key={d.email}>
              <code className="text-ink">{d.email}</code> — {d.role}
            </li>
          ))}
        </ul>
        <p className="mt-2 text-ink-3">
          The password is set by <code>AEGISX_DEMO_PASSWORD</code> on the server. For a local run it
          defaults to <code>aegisx-demo-2026</code>; a public deployment sets its own, so this
          README value does not unlock it.
        </p>
      </div>
    </div>
  )
}
