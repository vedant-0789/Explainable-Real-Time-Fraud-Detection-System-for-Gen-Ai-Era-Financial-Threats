/**
 * On-device tactic tagging. Compiled from the generated rules so the Python and
 * TypeScript layers cannot drift (see tacticRules.generated.ts).
 *
 * The spans stay on the device: they drive the phrase highlighting in the
 * customer's own view and are never part of the envelope sent to the bank.
 */
import { TACTIC_ORDER, TACTIC_RULES } from './tacticRules.generated'

export interface TacticSpan {
  start: number
  end: number
  tactic: string
  match: string
}

const COMPILED: Record<string, RegExp[]> = Object.fromEntries(
  Object.entries(TACTIC_RULES).map(([k, pats]) => [
    k,
    pats.map((p) => new RegExp(p, 'giu')),
  ]),
)

export const TACTIC_LABELS: Record<string, string> = {
  authority_impersonation: 'Claimed to be an authority',
  threat_of_penalty: 'Threatened arrest or account action',
  urgency: 'Applied time pressure',
  secrecy: 'Demanded secrecy',
  credential_request: 'Asked for OTP or credentials',
  remote_access: 'Asked to install remote-access software',
  payment_redirect: 'Directed payment to another account',
  reward_lure: 'Promised a reward or refund',
}

export const CRITICAL_TACTICS = new Set([
  'credential_request',
  'remote_access',
  'payment_redirect',
  'secrecy',
])

export function tagTactics(text: string): { tactics: string[]; spans: TacticSpan[] } {
  const low = (text ?? '').toLowerCase()
  const tactics: string[] = []
  const spans: TacticSpan[] = []
  for (const tactic of TACTIC_ORDER) {
    let hit = false
    for (const re of COMPILED[tactic] ?? []) {
      re.lastIndex = 0
      for (const m of low.matchAll(re)) {
        if (m.index === undefined) continue
        hit = true
        spans.push({
          start: m.index,
          end: m.index + m[0].length,
          tactic,
          match: text.slice(m.index, m.index + m[0].length),
        })
      }
    }
    if (hit) tactics.push(tactic)
  }
  spans.sort((a, b) => a.start - b.start || b.end - a.end)
  return { tactics, spans }
}

/** Non-overlapping spans, for rendering highlighted text safely. */
export function mergeSpans(spans: TacticSpan[]): TacticSpan[] {
  const out: TacticSpan[] = []
  for (const s of spans) {
    const last = out[out.length - 1]
    if (last && s.start < last.end) {
      if (s.end > last.end) last.end = s.end
      continue
    }
    out.push({ ...s })
  }
  return out
}
