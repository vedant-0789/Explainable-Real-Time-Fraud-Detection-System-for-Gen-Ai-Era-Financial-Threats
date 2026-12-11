import clsx from 'clsx'
import { NavLink, useNavigate } from 'react-router-dom'
import { clearSession, getUser } from '../lib/api'
import { useTheme } from '../lib/hooks'

/**
 * The disclaimer band is NOT a footer and cannot be dismissed.
 *
 * This app shows blocked payments, frozen accounts and rupee figures. It must
 * never be mistakable for a live banking system, and a line at the bottom of a
 * long page is not enough. @see docs/DESIGN.md
 */
export function PrototypeBand() {
  return (
    <div
      role="note"
      className="flex items-center justify-center gap-2 bg-ink px-3 py-1 text-center text-2xs font-medium text-canvas"
    >
      <span aria-hidden="true">●</span>
      Research prototype — simulated data, does not protect real money
    </div>
  )
}

const NAV = [
  { to: '/console', label: 'Console', role: 'analyst' },
  { to: '/queue', label: 'Alert queue', role: 'analyst' },
  { to: '/simulator', label: 'Attack simulator', role: null },
  { to: '/shield', label: 'Call shield', role: null },
  { to: '/phone', label: 'Phone view', role: null },
  { to: '/research', label: 'Model & research', role: null },
] as const

/**
 * `bleed` drops the main container's width cap and padding so a page can run
 * its own full-width sections. Only the landing page uses it: every
 * operational screen keeps the shared gutter, because a console whose margins
 * move between screens feels broken rather than designed.
 */
export function Shell({ children, bleed = false }: {
  children: React.ReactNode
  bleed?: boolean
}) {
  const user = getUser()
  const nav = useNavigate()
  const [theme, toggle] = useTheme()

  return (
    <div className="flex min-h-full flex-col">
      <PrototypeBand />
      <header className="sticky top-0 z-20 border-b border-border bg-surface/80 shadow-e1 backdrop-blur-xl backdrop-saturate-150 supports-[backdrop-filter]:bg-surface/65">
        {/* Two rows on narrow screens: identity and account controls stay on
            the first, the section nav gets its own scrollable row. Letting the
            nav wrap inline turned the header into a tall vertical column on a
            phone and pushed everything else off to the side. */}
        <div className="mx-auto flex max-w-[1400px] flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2">
          <NavLink to="/" className="flex items-baseline gap-2 font-semibold tracking-tight">
            AegisX
            <span className="text-2xs font-normal text-ink-3">scam interception</span>
          </NavLink>

          <nav
            aria-label="Main"
            className="order-last -mx-1 flex w-full items-center gap-0.5 overflow-x-auto px-1 pb-0.5 md:order-none md:ml-2 md:w-auto md:overflow-visible md:pb-0"
          >
            {NAV.filter((n) => !n.role || user).map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                className={({ isActive }) =>
                  clsx(
                    'shrink-0 whitespace-nowrap rounded-md px-3 py-1.5 text-xs font-medium transition-all duration-fast ease-out',
                    isActive ? 'bg-surface-2 text-ink' : 'text-ink-2 hover:text-ink',
                  )
                }
              >
                {n.label}
              </NavLink>
            ))}
          </nav>

          <div className="ml-auto flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={toggle}
              className="btn-ghost px-2 py-1 text-xs"
              aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
            >
              {theme === 'dark' ? 'Light' : 'Dark'}
            </button>
            {user ? (
              <>
                <span className="hidden text-xs text-ink-2 sm:inline">
                  {user.full_name} · <span className="text-ink-3">{user.role}</span>
                </span>
                <button
                  type="button"
                  className="btn-ghost px-2 py-1 text-xs"
                  onClick={() => {
                    clearSession()
                    nav('/')
                  }}
                >
                  Sign out
                </button>
              </>
            ) : (
              <NavLink to="/login" className="btn-primary px-3 py-1 text-xs">
                Analyst sign in
              </NavLink>
            )}
          </div>
        </div>
      </header>

      <main
        className={
          bleed
            ? 'w-full flex-1'
            : 'mx-auto w-full max-w-[1400px] flex-1 px-4 py-5'
        }
      >
        {children}
      </main>

      <footer className="border-t border-border px-4 py-4 text-2xs text-ink-3">
        <div className="mx-auto max-w-[1400px] space-y-1">
          <p>
            AegisX — privacy-preserving cross-channel scam interception. TY project, VIT Pune.
            Conversation transcripts never leave the device; the bank receives a score, tactic
            labels and timing only.
          </p>
          <p>
            All data shown is simulated. Metrics are generated by the scripts in{' '}
            <code>scripts/</code> and read from <code>results/</code>; none are hardcoded.
          </p>
        </div>
      </footer>
    </div>
  )
}
