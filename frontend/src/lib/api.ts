/**
 * The only place the frontend talks to the API.
 *
 * The v0 prototype read `fraud_probability` and `verdict`, which the API never
 * returned, and hardcoded a different port in two files. The fix here is
 * structural: one base URL, one fetch wrapper, and types that mirror the
 * backend's Pydantic models, so a mismatch is a compile error.
 */

export const API_BASE = import.meta.env.VITE_API_BASE ?? ''

/**
 * The customer the demo screens act as.
 *
 * Defined once. It was previously written inline as 'CUST0001' in three
 * places, and the seeded ids are zero-padded to six digits -- so every demo
 * payment from the phone view failed with "unknown customer". A constant
 * cannot drift from itself.
 */
export const DEMO_CUSTOMER_ID = 'CUST000001' 

const TOKEN_KEY = 'aegisx.token'
const USER_KEY = 'aegisx.user'

export interface SessionUser {
  email: string
  full_name: string
  role: 'customer' | 'analyst' | 'admin'
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}
export function getUser(): SessionUser | null {
  const raw = localStorage.getItem(USER_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw) as SessionUser
  } catch {
    return null
  }
}
export function setSession(token: string, user: SessionUser): void {
  localStorage.setItem(TOKEN_KEY, token)
  localStorage.setItem(USER_KEY, JSON.stringify(user))
}
export function clearSession(): void {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly requestId?: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (!headers.has('Content-Type') && init.body && typeof init.body === 'string') {
    headers.set('Content-Type', 'application/json')
  }
  const tok = getToken()
  if (tok) headers.set('Authorization', `Bearer ${tok}`)

  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, { ...init, headers })
  } catch {
    throw new ApiError(0, 'Cannot reach the API. Is the backend running on port 8000?')
  }
  const rid = res.headers.get('x-request-id') ?? undefined

  if (res.status === 401 && tok) {
    clearSession()
  }
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`
    try {
      const body = (await res.json()) as { detail?: unknown }
      if (typeof body.detail === 'string') detail = body.detail
      else if (body.detail) detail = JSON.stringify(body.detail)
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail, rid)
  }
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

// ---------- types mirroring the backend ----------

export interface Decision {
  payment_id: string
  risk_score: number
  risk_band: 'low' | 'medium' | 'high' | 'critical'
  action: 'approve' | 'verify' | 'hold' | 'block'
  status: string
  expected_costs: Record<string, number>
  conversation_envelope: {
    conv_present: boolean
    conv_score: number
    conv_age_minutes: number
    conv_count_72h: number
    tactics: string[]
  }
  counterfactual: {
    p_with_conversation: number
    p_without_conversation: number
    action_with: string
    action_without: string
    changed: boolean
    statement: string
  }
  customer_warning: CustomerWarning | null
}

export interface CustomerWarning {
  lang: string
  headline: string
  reasons: { tactic: string; label: string; rebuttal: string }[]
  action: string
  amount: number
  payee_is_new: boolean
  helpline: string
}

export interface PaymentRow {
  id: string
  customer_id: string
  created_at: string
  amount: number
  payee_id: string
  payee_label: string
  risk_score: number
  risk_band: 'low' | 'medium' | 'high' | 'critical'
  action: 'approve' | 'verify' | 'hold' | 'block'
  status: string
  is_simulated: boolean
  scenario: string
}

export interface ShapContribution {
  feature: string
  label: string
  value: number
  shap: number
  direction: 'raises' | 'lowers'
  channel: 'payment' | 'conversation'
}

export interface Explanation {
  base_value: number
  contributions: ShapContribution[]
  channel_totals: { payment: number; conversation: number }
}

export interface PaymentDetail extends PaymentRow {
  explanation: Explanation
  expected_costs: Record<string, number>
  conv_envelope: Record<string, unknown>
  counterfactual: Partial<Decision['counterfactual']>
  evidence_guard: Partial<{
    applied: boolean
    model_score: number
    score_used: number
    why: string
  }>
  features: Record<string, number>
  case: { id: string; state: string; disposition: string; notes: string; assignee: string } | null
}

export interface CaseRow {
  case_id: string
  state: string
  disposition: string
  assignee: string
  payment_id: string
  customer_id: string
  amount: number
  risk_score: number
  risk_band: PaymentRow['risk_band']
  action: PaymentRow['action']
  status: string
  created_at: string
  tactics: string[]
  scenario: string
}

export interface ConversationRow {
  id: string
  customer_id: string
  ended_at: string
  channel: string
  score: number
  tactics: string[]
  duration_seconds: number
  is_simulated: boolean
  excerpt: string | null
}

export interface AttackResult {
  scenario: string
  title: string
  summary: string
  customer: { id: string; name: string; age_band: string; lang: string }
  conversation: {
    id: string
    score: number
    tactics: string[]
    ended_at: string
    transcript_left_device: boolean
    timeline: {
      index: number
      speaker: string
      text: string
      cumulative_score: number
      tactics: string[]
      at: string
    }[]
  }
  payment: { id: string; amount: number; payee_id: string; status: string }
  /**
   * NOTE: the simulate endpoint returns a NARROWER decision than
   * /api/payments/authorise -- there is no `status` or `payment_id` on it,
   * because the status belongs to `payment` above. Spelling that out here
   * rather than reusing `Decision` is deliberate: reading a field the API does
   * not send is the exact bug that broke the v0 frontend.
   */
  decision: Omit<Decision, 'payment_id' | 'status'>
  explanation: Explanation
  is_simulated: boolean
}

export interface Health {
  status: string
  env: string
  database: string
  artifacts: Record<string, boolean>
  configuration_warnings: string[]
  disclaimer: string
}

export interface Summary {
  payments_total: number
  by_action: Record<string, number>
  by_risk_band: Record<string, number>
  open_cases: number
  escalated_cases: number
  value_withheld_inr: number
  conversations_total: number
  conversations_high_risk: number
  analyst_feedback: Record<string, number>
}

// ---------- endpoints ----------

export const api = {
  health: () => request<Health>('/api/health'),

  async login(email: string, password: string) {
    const body = new URLSearchParams({ username: email, password })
    const res = await fetch(`${API_BASE}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body,
    })
    if (!res.ok) {
      const d = (await res.json().catch(() => ({}))) as { detail?: string }
      throw new ApiError(res.status, d.detail ?? 'Sign-in failed')
    }
    const data = (await res.json()) as {
      access_token: string
      role: SessionUser['role']
      email: string
      full_name: string
    }
    setSession(data.access_token, {
      email: data.email,
      full_name: data.full_name,
      role: data.role,
    })
    return data
  },

  authorise: (body: {
    customer_id: string
    amount: number
    payee_id: string
    payee_label?: string
    is_new_device?: boolean
    screen_share_active?: boolean
    session_seconds?: number
    amount_edits?: number
  }) =>
    request<Decision>('/api/payments/authorise', {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  payments: (q: Record<string, string | number | undefined> = {}) => {
    const s = new URLSearchParams()
    for (const [k, v] of Object.entries(q)) if (v !== undefined && v !== '') s.set(k, String(v))
    return request<PaymentRow[]>(`/api/payments?${s.toString()}`)
  },

  payment: (id: string) => request<PaymentDetail>(`/api/payments/${id}`),

  caseAction: (id: string, body: { action: string; disposition?: string; note?: string }) =>
    request<{ payment_id: string; status: string; case_state: string; account_frozen: boolean }>(
      `/api/payments/${id}/case-action`,
      { method: 'POST', body: JSON.stringify(body) },
    ),

  feedback: (id: string, body: { label: string; was_action_right: boolean; comment?: string }) =>
    request<{ ok: boolean }>(`/api/payments/${id}/feedback`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  cases: (state?: string) =>
    request<CaseRow[]>(`/api/cases${state ? `?state=${state}` : ''}`),

  conversations: (customer_id?: string) =>
    request<ConversationRow[]>(
      `/api/conversations${customer_id ? `?customer_id=${customer_id}` : ''}`,
    ),

  submitEnvelope: (body: {
    customer_id: string
    score: number
    tactics: string[]
    channel?: string
    duration_seconds?: number
    detector_version?: string
  }) =>
    request<{ conversation_id: string; stored: string; transcript_received: boolean }>(
      '/api/conversations/envelope',
      { method: 'POST', body: JSON.stringify(body) },
    ),

  analyseLocalFallback: (text: string) =>
    request<{ score: number; tactics: string[]; computed: string; note: string }>(
      '/api/conversations/analyse-local',
      { method: 'POST', body: JSON.stringify({ text }) },
    ),

  scenarios: () =>
    request<{ key: string; title: string; summary: string; channel: string; turns: number }[]>(
      '/api/simulate/scenarios',
    ),

  runAttack: (scenario: string, customer_id?: string) =>
    request<AttackResult>('/api/simulate/attack', {
      method: 'POST',
      body: JSON.stringify({ scenario, customer_id: customer_id ?? null }),
    }),

  summary: () => request<Summary>('/api/dashboard/summary'),
  results: () => request<Record<string, unknown>>('/api/meta/results'),
  modelCard: () => request<Record<string, unknown>>('/api/meta/model-card'),
  privacy: () => request<Record<string, unknown>>('/api/meta/privacy'),
  policyCosts: () => request<Record<string, unknown>>('/api/meta/policy-costs'),
  payeeNetwork: (id: string) =>
    request<{
      focus: string
      nodes: { id: string; type: string; label: string; fan_in?: number }[]
      edges: { source: string; target: string; amount: number; risk_band: string; status: string }[]
      fan_in_customers: number
    }>(`/api/payees/${id}/network`),
  audit: () =>
    request<
      { id: number; at: string; actor: string; action: string; target: string; payload: unknown; entry_hash: string }[]
    >('/api/audit'),
  auditVerify: () => request<{ valid: boolean; entries: number; head?: string; broken_at_id?: number }>(
    '/api/audit/verify',
  ),
  drift: () => request<Record<string, unknown>>('/api/meta/drift'),
}
