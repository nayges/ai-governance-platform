import { useState } from 'react'
import { api } from '../api'
import { Badge, ErrorBox, Loading, PageHeader, Section, Spinner } from '../components/ui'
import { fmtDateTime } from '../format'
import { useLoad } from '../state'
import type { Verify } from '../types'

export default function Audit() {
  const [action, setAction] = useState('')
  const ev = useLoad(() => api.auditEvents({ action, limit: '200' }), [action])
  const [verify, setVerify] = useState<Verify | null>(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [exported, setExported] = useState<{ sha256: string; count: number; head: string } | null>(null)
  async function runVerify() {
    setBusy('verify'); setError('')
    try { setVerify(await api.verify()) } catch (e) { setError((e as Error).message) } finally { setBusy('') }
  }
  async function exportAs(format: 'jsonl' | 'csv') {
    setBusy(format); setError('')
    try {
      const r = await api.exportAudit(format)
      const a = document.createElement('a'); a.href = URL.createObjectURL(r.blob); a.download = `audit-log.${format}`; a.click()
      setExported({ sha256: r.sha256, count: r.count, head: r.head })
    } catch (e) { setError((e as Error).message) } finally { setBusy('') }
  }
  return (
    <>
      <PageHeader title="Audit trail" subtitle="Append-only, hash-chained log. A database trigger rejects UPDATE and DELETE; verification recomputes every hash." />
      <Section title="Integrity" actions={<div className="flex flex-wrap gap-2">
        <button className="btn-primary" data-testid="verify-audit" disabled={!!busy} onClick={runVerify}>{busy === 'verify' && <Spinner />}Verify chain</button>
        <button className="btn-secondary" data-testid="export-jsonl" disabled={!!busy} onClick={() => exportAs('jsonl')}>Export JSONL</button>
        <button className="btn-secondary" data-testid="export-csv" disabled={!!busy} onClick={() => exportAs('csv')}>Export CSV</button></div>}>
        <ErrorBox message={error} />
        {verify && (
          <div data-testid="verify-result" className={`rounded-lg p-3 text-sm ${verify.valid ? 'bg-emerald-50 text-emerald-900' : 'bg-rose-50 text-rose-900'}`}>
            <strong>{verify.valid ? 'Chain valid' : `Chain broken at seq ${verify.first_invalid_seq}`}</strong> — checked {verify.checked} of {verify.events} events at {fmtDateTime(verify.verified_at)}.
            {verify.reason && <> Reason: {verify.reason}.</>}<div className="mt-1 break-all font-mono text-xs">head {verify.head_hash}</div>
            <div className="mt-1 text-xs">{verify.method}</div>
          </div>
        )}
        {exported && <p className="mt-2 break-all text-xs text-slate-600" data-testid="export-result">Exported {exported.count} events · SHA-256 {exported.sha256} · chain head {exported.head.slice(0, 16)}…</p>}
        {!verify && !exported && <p className="text-sm text-slate-500">Run verification or download an export with its SHA-256 for offline checking (see docs/API.md).</p>}
      </Section>
      <div className="flex gap-2"><input aria-label="Filter by action" className="input max-w-xs" placeholder="Filter by action, e.g. review.approved" value={action} onChange={(e) => setAction(e.target.value.trim())} /></div>
      {ev.loading && !ev.data ? <Loading /> : ev.error ? <ErrorBox message={ev.error} /> : (
        <div className="card overflow-x-auto p-0"><table className="w-full min-w-[760px] text-sm" data-testid="audit-table">
          <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500 dark:bg-slate-800"><tr><th className="px-4 py-2">Seq</th><th>When</th><th>Actor</th><th>Action</th><th>Entity</th><th>Hash</th></tr></thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">{ev.data!.map((e) => (
            <tr key={e.seq}><td className="px-4 py-1.5 font-mono text-xs">{e.seq}</td><td className="text-xs">{fmtDateTime(e.occurred_at)}</td><td>{e.actor_id} <Badge text={e.actor_role} /></td>
              <td className="font-medium">{e.action}</td><td className="text-xs">{e.entity_type} {e.entity_id.slice(0, 8)}</td><td className="font-mono text-xs text-slate-500">{e.hash.slice(0, 12)}…</td></tr>))}</tbody></table></div>
      )}
    </>
  )
}
