import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { Badge, EmptyState, ErrorBox, Loading, PageHeader, Section, Spinner } from '../components/ui'
import { fmtDate, newKey, statusClass, tierClass } from '../format'
import { useApp, useLoad } from '../state'

export default function Systems() {
  const { me } = useApp()
  const [tier, setTier] = useState('')
  const [q, setQ] = useState('')
  const list = useLoad(() => api.systems({ tier, q }), [tier, q])
  const [showForm, setShowForm] = useState(false)
  const canCreate = me?.role === 'owner' || me?.role === 'admin'
  return (
    <>
      <PageHeader title="AI system inventory" subtitle="Every AI system with owner, purpose, internal risk tier and approval status"
        actions={canCreate && <button data-testid="new-system" className="btn-primary" onClick={() => setShowForm((s) => !s)}>{showForm ? 'Close' : 'Register system'}</button>} />
      {showForm && <NewSystem />}
      <div className="flex flex-wrap gap-3">
        <input aria-label="Search systems" placeholder="Search name, ref or business unit" className="input max-w-xs" value={q} onChange={(e) => setQ(e.target.value)} />
        <select aria-label="Filter by tier" className="input w-auto" value={tier} onChange={(e) => setTier(e.target.value)}>
          <option value="">All tiers</option>{['low', 'medium', 'high', 'unacceptable', 'unassessed'].map((t) => <option key={t}>{t}</option>)}
        </select>
      </div>
      {list.loading && !list.data ? <Loading /> : list.error ? <ErrorBox message={list.error} /> : list.data!.length === 0 ? (
        <EmptyState title="No systems match">Register a system or load the demo scenario from the dashboard.</EmptyState>
      ) : (
        <div className="card overflow-x-auto p-0">
          <table className="w-full min-w-[760px] text-sm" data-testid="systems-table">
            <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500"><tr><th className="px-4 py-2">System</th><th>Owner</th><th>Deployment</th><th>Tier</th><th>Score</th><th>Approval</th><th>Next review</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {list.data!.map((s) => (
                <tr key={s.id} data-testid={`row-${s.ref}`} className="hover:bg-slate-50">
                  <td className="px-4 py-2"><Link className="font-medium text-indigo-700 hover:underline" to={`/systems/${s.id}`}>{s.ref} · {s.name}</Link><div className="text-xs text-slate-500">{s.business_unit}{s.vendor ? ` · ${s.vendor}` : ''}</div></td>
                  <td>{s.owner.name}</td><td>{s.deployment_status}</td>
                  <td><Badge text={s.risk_tier ?? 'unassessed'} cls={tierClass[s.risk_tier ?? 'unassessed']} /></td>
                  <td>{s.risk_score ?? '—'}</td><td><Badge text={s.approval_status} cls={statusClass[s.approval_status]} /></td>
                  <td className={s.next_review_due && s.next_review_due < new Date().toISOString().slice(0, 10) ? 'font-medium text-rose-700' : ''}>{fmtDate(s.next_review_due)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}

function NewSystem() {
  const nav = useNavigate()
  const [f, setF] = useState({ name: '', description: '', purpose: '', business_unit: '', model_type: '', vendor: '', deployment_status: 'proposed' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [key] = useState(newKey)
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError('')
    try { const s = await api.createSystem({ ...f, vendor: f.vendor || null }, key); nav(`/systems/${s.id}`) } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  return (
    <Section title="Register an AI system" subtitle="You become the accountable owner. Next step: the risk questionnaire.">
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2" data-testid="system-form">
        <div><label className="label" htmlFor="f-name">Name</label><input id="f-name" className="input" required minLength={3} value={f.name} onChange={set('name')} /></div>
        <div><label className="label" htmlFor="f-bu">Business unit</label><input id="f-bu" className="input" required value={f.business_unit} onChange={set('business_unit')} /></div>
        <div className="sm:col-span-2"><label className="label" htmlFor="f-desc">Description</label><textarea id="f-desc" className="input" required minLength={3} value={f.description} onChange={set('description')} /></div>
        <div className="sm:col-span-2"><label className="label" htmlFor="f-purpose">Intended purpose</label><textarea id="f-purpose" className="input" required minLength={3} value={f.purpose} onChange={set('purpose')} /></div>
        <div><label className="label" htmlFor="f-model">Model type</label><input id="f-model" className="input" required value={f.model_type} onChange={set('model_type')} /></div>
        <div><label className="label" htmlFor="f-vendor">Vendor (optional)</label><input id="f-vendor" className="input" value={f.vendor} onChange={set('vendor')} /></div>
        <div><label className="label" htmlFor="f-dep">Deployment status</label>
          <select id="f-dep" className="input" value={f.deployment_status} onChange={set('deployment_status')}>{['proposed', 'development', 'production'].map((s) => <option key={s}>{s}</option>)}</select></div>
        <div className="flex items-end"><button className="btn-primary" disabled={busy} data-testid="create-system">{busy && <Spinner />}Register</button></div>
        <div className="sm:col-span-2"><ErrorBox message={error} /></div>
      </form>
    </Section>
  )
}
