/** Money is formatted in exactly one place. @see docs/DESIGN.md */

const INR = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
})
const INR_PAISE = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

export function formatINR(v: number | null | undefined, paise = false): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  return (paise ? INR_PAISE : INR).format(v)
}

/** Indian-style compact money for tiles: 1.2 L, 4.3 Cr. */
export function formatINRCompact(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  const a = Math.abs(v)
  if (a >= 1e7) return `₹${(v / 1e7).toFixed(a >= 1e8 ? 0 : 1)} Cr`
  if (a >= 1e5) return `₹${(v / 1e5).toFixed(a >= 1e6 ? 0 : 1)} L`
  if (a >= 1e3) return `₹${(v / 1e3).toFixed(0)}k`
  return INR.format(v)
}

export function pct(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  return `${(v * 100).toFixed(digits)}%`
}

export function fixed(v: number | null | undefined, digits = 3): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  return v.toFixed(digits)
}

export function relativeTime(iso: string | Date | null | undefined): string {
  if (!iso) return '—'
  const t = typeof iso === 'string' ? new Date(iso) : iso
  const s = Math.round((Date.now() - t.getTime()) / 1000)
  if (!Number.isFinite(s)) return '—'
  if (s < 60) return `${Math.max(0, s)}s ago`
  if (s < 3600) return `${Math.round(s / 60)}m ago`
  if (s < 86400) return `${Math.round(s / 3600)}h ago`
  return `${Math.round(s / 86400)}d ago`
}

export function minutesLabel(mins: number | null | undefined): string {
  if (mins === null || mins === undefined || !Number.isFinite(mins)) return '—'
  if (mins < 1) return 'less than a minute'
  if (mins < 90) return `${Math.round(mins)} min`
  const h = mins / 60
  if (h < 36) return `${h.toFixed(1)} h`
  return `${Math.round(h / 24)} d`
}
