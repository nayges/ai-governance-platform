import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../api'
import { Badge, EmptyState, ErrorBox, GateList, Loading, PageHeader, Spinner } from '../components/ui'
import { fmtDate, fmtDateTime, statusClass, tierClass } from '../format'
import { useApp, useLoad } from '../state'
import type { Review } from '../types'

export default function Reviews() {
  const [status, setStatus] = useState('requested')
  const list = useLoad(() => api.reviews(status || undefined), [status])
  return (
    <>
      <PageHeader title="Reviews & approvals" subtitle="Reviewers decide; owners and requesters cannot approve their own systems. Approval requires every gate to pass." />
      <div className="flex gap-2" role="tablist">
        {[['requested', 'Open'], ['', 'All']].map(([v, l]) => (
          <button key={l} role="tab" aria-selected={status === v} className={status === v ? 'btn-primary' : 'btn-secondary'} onClick={() => setStatus(v)}>{l}</button>
        ))}
      </div>
      {list.loading && !list.data ? <Loading /> : list.error ? <ErrorBox message={list.error} /> : list.data!.length === 0 ? (
        <EmptyState title="No reviews">Owners request a review from a system page after submitting the risk assessment.</EmptyState>
      ) : (
        <div className="space-y-4">{list.data!.map((r) => <ReviewCard key={r.id} review={r} onChange={list.reload} />)}</div>
      )}
    </>
  )
}

export function ReviewCard({ review: r, onChange }: { review: Review; onChange: () => void }) {
  const { me } = useApp()
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState<ApiError | null>(null)
  async function act(action: 'approve' | 'reject' | 'request-changes') {
    setBusy(action); setError(null)
    try { await api.decide(r.id, action, note); onChange() } catch (e) { setError(e as ApiError) } finally { setBusy('') }
  }
  const open = r.status === 'requested'
  return (
    <article className="card" data-testid={`review-${r.system?.ref}`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <Link to={`/systems/${r.system_id}`} className="font-semibold text-indigo-700 hover:underline">{r.system?.ref} · {r.system?.name}</Link>
          <div className="mt-1 flex flex-wrap gap-2 text-xs">
            <Badge text={`${r.kind} review`} /><Badge text={r.system?.risk_tier ?? 'unassessed'} cls={tierClass[r.system?.risk_tier ?? 'unassessed']} />
            <Badge text={r.status} cls={statusClass[r.status]} testId="review-status" />
            {r.overdue && <Badge text="overdue" cls="bg-rose-100 text-rose-800" />}
          </div>
        </div>
        <div className="text-right text-xs text-slate-500">Due {fmtDate(r.due_date)}<br />Requested by {r.requested_by}</div>
      </div>
      {open && <div className="mt-3"><h3 className="mb-1 text-sm font-medium">Approval gates (live)</h3><GateList gates={r.gates ?? []} testId="review-gates" /></div>}
      {!open && <p className="mt-3 text-sm text-slate-600">Decided by <strong>{r.decided_by}</strong> on {fmtDateTime(r.decided_at)}{r.decision_note && <> — “{r.decision_note}”</>}</p>}
      {open && me?.role === 'reviewer' && (
        <div className="mt-4 space-y-2">
          <label className="label" htmlFor={`note-${r.id}`}>Decision note</label>
          <textarea id={`note-${r.id}`} className="input" rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Required for reject / request changes (≥ 10 characters)" />
          <div className="flex flex-wrap gap-2">
            <button data-testid="approve" className="btn-primary" disabled={!!busy} onClick={() => act('approve')}>{busy === 'approve' && <Spinner />}Approve</button>
            <button data-testid="request-changes" className="btn-secondary" disabled={!!busy} onClick={() => act('request-changes')}>Request changes</button>
            <button data-testid="reject" className="btn-secondary" disabled={!!busy} onClick={() => act('reject')}>Reject</button>
          </div>
        </div>
      )}
      {open && me && me.role !== 'reviewer' && <p className="mt-3 text-xs text-slate-500">Only reviewers can decide. You are acting as {me.role}.</p>}
      {error && <div className="mt-3 space-y-2" data-testid="decision-error"><ErrorBox message={error.message} />{error.issues.length > 0 && <GateList gates={error.issues} testId="blocked-gates" />}</div>}
    </article>
  )
}
