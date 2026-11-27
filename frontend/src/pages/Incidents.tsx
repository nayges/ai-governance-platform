import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { Badge, EmptyState, ErrorBox, Loading, PageHeader, Section, Spinner } from '../components/ui'
import { fmtDateTime, sevClass, statusClass } from '../format'
import { useApp, useLoad } from '../state'
import type { Incident } from '../types'

export default function Incidents() {
  const { me } = useApp()
  const [params] = useSearchParams()
  const list = useLoad(() => api.incidents(), [])
  const systems = useLoad(() => api.systems(), [])
  const canReport = me?.role !== 'auditor'
  return (
    <>
      <PageHeader title="Incidents" subtitle="An open high or critical incident blocks approval of its system until resolved" />
      {canReport && systems.data && <ReportForm systems={systems.data.map((s) => ({ id: s.id, label: `${s.ref} · ${s.name}` }))} initial={params.get('system') ?? ''} onDone={list.reload} />}
      {list.loading && !list.data ? <Loading /> : list.error ? <ErrorBox message={list.error} /> : list.data!.length === 0 ? (
        <EmptyState title="No incidents recorded" />
      ) : (
        <div className="space-y-3" data-testid="incident-list">{list.data!.map((i) => <IncidentCard key={i.id} i={i} onChange={list.reload} />)}</div>
      )}
    </>
  )
}

function IncidentCard({ i, onChange }: { i: Incident; onChange: () => void }) {
  const { me } = useApp()
  const [resolution, setResolution] = useState('')
  const [error, setError] = useState('')
  const canUpdate = me?.role === 'admin' || me?.role === 'reviewer' || me?.role === 'owner'
  const canResolve = me?.role === 'admin' || me?.role === 'reviewer'
  const go = async (status: string) => { setError(''); try { await api.incidentStatus(i.id, status, resolution); onChange() } catch (e) { setError((e as Error).message) } }
  return (
    <article className="card" data-testid={`incident-${i.ref}`}>
      <div className="flex flex-wrap items-center gap-2"><strong>{i.ref}</strong><span>{i.title}</span><Badge text={i.severity} cls={sevClass[i.severity]} /><Badge text={i.status} cls={statusClass[i.status]} testId="incident-status" />
        {i.system && <Link className="text-sm text-indigo-700 hover:underline" to={`/systems/${i.system.id}?tab=incidents`}>{i.system.ref} · {i.system.name}</Link>}</div>
      <p className="mt-2 text-sm text-slate-600">{i.description}</p>
      <p className="mt-1 text-xs text-slate-500">Occurred {fmtDateTime(i.occurred_at)} · reported by {i.reported_by}{i.resolved_by && ` · resolved by ${i.resolved_by} ${fmtDateTime(i.resolved_at)}`}</p>
      {i.resolution && <p className="mt-1 text-sm text-emerald-700">Resolution: {i.resolution}</p>}
      {canUpdate && i.status !== 'resolved' && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {i.status === 'open' && <button className="btn-secondary px-3 py-1 text-xs" onClick={() => go('investigating')}>Start investigating</button>}
          {canResolve ? <>
            <input aria-label={`Resolution for ${i.ref}`} className="input max-w-md py-1 text-xs" placeholder="Resolution (≥ 10 characters)" value={resolution} onChange={(e) => setResolution(e.target.value)} />
            <button className="btn-primary px-3 py-1 text-xs" data-testid="resolve-incident" onClick={() => go('resolved')}>Resolve</button>
          </> : <span className="text-xs text-slate-500">A reviewer or admin resolves incidents.</span>}
        </div>
      )}
      {error && <div className="mt-2"><ErrorBox message={error} /></div>}
    </article>
  )
}

/** Current time as a datetime-local value in the browser's zone (toISOString would give UTC and land in the future west of UTC). */
function localNow() {
  const d = new Date()
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset())
  return d.toISOString().slice(0, 16)
}

function ReportForm({ systems, initial, onDone }: { systems: { id: string; label: string }[]; initial: string; onDone: () => void }) {
  const [f, setF] = useState({ system_id: initial, severity: 'medium', title: '', description: '', occurred_at: localNow() })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError('')
    try { await api.reportIncident({ ...f, occurred_at: new Date(f.occurred_at).toISOString() }); setF({ ...f, title: '', description: '' }); onDone() } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  return (
    <Section title="Report an incident">
      <form className="grid gap-3 sm:grid-cols-4" onSubmit={submit} data-testid="incident-form">
        <select aria-label="System" required className="input sm:col-span-2" value={f.system_id} onChange={(e) => setF({ ...f, system_id: e.target.value })}><option value="">Select system…</option>{systems.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</select>
        <select aria-label="Severity" className="input" value={f.severity} onChange={(e) => setF({ ...f, severity: e.target.value })}>{['low', 'medium', 'high', 'critical'].map((s) => <option key={s}>{s}</option>)}</select>
        <input aria-label="Occurred at" type="datetime-local" className="input" value={f.occurred_at} onChange={(e) => setF({ ...f, occurred_at: e.target.value })} />
        <input aria-label="Incident title" required minLength={5} className="input sm:col-span-4" placeholder="Title" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
        <textarea aria-label="Incident description" required minLength={10} className="input sm:col-span-4" rows={2} placeholder="What happened, who was affected, how it was detected" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />
        <div><button className="btn-primary" disabled={busy} data-testid="report-incident">{busy && <Spinner />}Report</button></div>
        <div className="sm:col-span-3"><ErrorBox message={error} /></div>
      </form>
    </Section>
  )
}
