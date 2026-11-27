export const pct = (v: number | null | undefined) => (v === null || v === undefined ? 'n/a' : `${(v * 100).toFixed(1)}%`)
export const fmtDate = (iso: string | null | undefined) => (iso ? new Date(iso.length === 10 ? `${iso}T12:00:00Z` : iso).toLocaleDateString('en-CA', { timeZone: 'America/Toronto', dateStyle: 'medium' }) : '—')
export const fmtDateTime = (iso: string | null | undefined) => (iso ? new Date(iso).toLocaleString('en-CA', { timeZone: 'America/Toronto', dateStyle: 'medium', timeStyle: 'short' }) : '—')
export const label = (s: string | null | undefined) => (s ? s.replace(/_/g, ' ') : '—')
export const tierClass: Record<string, string> = {
  low: 'bg-emerald-100 text-emerald-800', medium: 'bg-amber-100 text-amber-800', high: 'bg-orange-100 text-orange-800',
  unacceptable: 'bg-rose-100 text-rose-800', unassessed: 'bg-slate-100 text-slate-600',
}
export const statusClass: Record<string, string> = {
  approved: 'bg-emerald-100 text-emerald-800', accepted: 'bg-emerald-100 text-emerald-800', implemented: 'bg-emerald-100 text-emerald-800',
  resolved: 'bg-emerald-100 text-emerald-800', in_review: 'bg-violet-100 text-violet-800', requested: 'bg-violet-100 text-violet-800',
  submitted: 'bg-sky-100 text-sky-800', assessed: 'bg-sky-100 text-sky-800', investigating: 'bg-amber-100 text-amber-800',
  planned: 'bg-amber-100 text-amber-800', changes_requested: 'bg-amber-100 text-amber-800', draft: 'bg-slate-100 text-slate-600',
  open: 'bg-rose-100 text-rose-800', rejected: 'bg-rose-100 text-rose-800', not_applicable: 'bg-slate-100 text-slate-600',
  suspended: 'bg-rose-100 text-rose-800', closed: 'bg-slate-100 text-slate-600', mitigated: 'bg-emerald-100 text-emerald-800',
}
export const sevClass: Record<string, string> = {
  critical: 'bg-rose-100 text-rose-800', high: 'bg-orange-100 text-orange-800', medium: 'bg-amber-100 text-amber-800', low: 'bg-sky-100 text-sky-800',
}
export const newKey = () => (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`)
