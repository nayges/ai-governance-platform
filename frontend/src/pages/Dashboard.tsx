import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { Badge, EmptyState, ErrorBox, Kpi, Loading, PageHeader, Section, Spinner } from '../components/ui'
import { fmtDate, label, pct, sevClass, tierClass } from '../format'
import { useApp, useLoad } from '../state'

const TIER_COLORS: Record<string, string> = { low: '#10b981', medium: '#f59e0b', high: '#f97316', unacceptable: '#e11d48', unassessed: '#94a3b8' }
const TIERS = ['low', 'medium', 'high', 'unacceptable', 'unassessed']

export default function Dashboard() {
  const { meta, me } = useApp()
  const dash = useLoad(() => api.dashboard(), [])
  const rem = useLoad(() => api.reminders(), [])
  const inc = useLoad(() => api.incidents(), [])
  const [seeding, setSeeding] = useState(false)
  const [seedError, setSeedError] = useState('')

  async function seed() {
    setSeeding(true); setSeedError('')
    try { await api.seed(); dash.reload(); rem.reload(); inc.reload() } catch (e) { setSeedError((e as Error).message) } finally { setSeeding(false) }
  }

  if (dash.loading && !dash.data) return <Loading />
  if (dash.error) return <ErrorBox message={dash.error} />
  const d = dash.data!
  if (d.systems === 0) {
    return (
      <EmptyState title="No AI systems registered yet" action={meta?.mode === 'demo' && (
        <div className="space-y-2">
          <button data-testid="seed-button" className="btn-primary" disabled={seeding || me?.role !== 'admin'} onClick={seed}>
            {seeding && <Spinner />}Load fictional demo scenario (15 systems)</button>
          {me?.role !== 'admin' && <p className="text-xs text-slate-500">Switch to the admin persona to load the demo.</p>}
          <ErrorBox message={seedError} />
        </div>
      )}>
        Register a system in the inventory, or load the synthetic scenario for the fictional insurer “Lumen Ridge Mutual”.
        The scenario is replayed through the normal workflow, so every metric and audit event is computed, not hard-coded.
      </EmptyState>
    )
  }
  const tierData = TIERS.map((t) => ({ tier: t, count: d.tiers[t] ?? 0 }))
  const openInc = (inc.data ?? []).filter((i) => i.status !== 'resolved')
  return (
    <>
      <PageHeader title="Governance dashboard" subtitle={<>Portfolio of {d.systems} AI systems · as of {fmtDate(d.as_of)} · every figure shows its formula and sample size</>} />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {d.metrics.map((m) => (
          <div key={m.key} title={m.method}>
            <Kpi testId={`metric-${m.key}`} label={m.label} value={m.key === 'overdue_reviews' ? m.value : pct(m.value)}
              hint={m.key === 'overdue_reviews' ? `of ${m.denominator} active systems` : `${m.numerator} / ${m.denominator} · n = ${m.n_systems} systems`} />
          </div>
        ))}
      </div>
      <details className="card text-sm" data-testid="metric-methods">
        <summary className="cursor-pointer font-medium text-slate-700">How these metrics are measured</summary>
        <ul className="mt-3 list-disc space-y-1 pl-5 text-slate-600">{d.metrics.map((m) => <li key={m.key}><strong>{m.label}:</strong> {m.method}</li>)}</ul>
      </details>
      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Internal risk tiers" subtitle="From the transparent questionnaire score; not a legal classification">
          <div className="h-56" data-testid="tier-chart">
            <ResponsiveContainer>
              <BarChart data={tierData}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="tier" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} width={30} />
                <Tooltip />
                <Bar dataKey="count" name="Systems" isAnimationActive={false}>{tierData.map((t) => <Cell key={t.tier} fill={TIER_COLORS[t.tier]} />)}</Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-2 flex flex-wrap gap-2 text-xs">{Object.entries(d.approval_status).map(([k, v]) => <Badge key={k} text={`${label(k)}: ${v}`} />)}</div>
        </Section>
        <Section title="Review reminders" subtitle={`Overdue and due within ${rem.data?.window_days ?? 30} days · in-app only, nothing is emailed`}>
          {rem.error && <ErrorBox message={rem.error} />}
          {rem.data && rem.data.items.length === 0 && <p className="text-sm text-slate-500">Nothing due.</p>}
          <ul className="divide-y divide-slate-100" data-testid="reminders">
            {rem.data?.items.map((r) => (
              <li key={`${r.system_id}-${r.kind}`} className="flex items-center justify-between gap-3 py-2 text-sm">
                <Link to={`/systems/${r.system_id}`} className="font-medium text-indigo-700 hover:underline">{r.ref} · {r.name}</Link>
                <span className={`badge ${r.kind.includes('overdue') ? 'bg-rose-100 text-rose-800' : 'bg-amber-100 text-amber-800'}`}>
                  {r.kind === 'periodic_due_soon' ? `due in ${r.days} d` : `${label(r.kind)} · ${r.days} d`}</span>
              </li>
            ))}
          </ul>
        </Section>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Systems needing attention" subtitle="Missing evidence, open incidents or overdue reviews">
          <table className="w-full text-sm" data-testid="attention-table">
            <thead><tr className="text-left text-xs uppercase text-slate-500"><th className="py-1">System</th><th>Evidence</th><th>Issues</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {Object.entries(d.per_system).filter(([, m]) => m.missing_evidence.length || m.review_overdue || m.open_incidents).map(([ref, m]) => (
                <tr key={ref}><td className="py-1.5 font-medium">{ref}</td><td>{pct(m.evidence_completeness)}</td>
                  <td className="space-x-1">{m.missing_evidence.length > 0 && <Badge text={`${m.missing_evidence.length} controls missing evidence`} cls="bg-amber-100 text-amber-800" />}
                    {m.review_overdue && <Badge text="review overdue" cls="bg-rose-100 text-rose-800" />}
                    {m.open_incidents > 0 && <Badge text={`${m.open_incidents} open incident`} cls="bg-orange-100 text-orange-800" />}</td></tr>
              ))}
            </tbody>
          </table>
        </Section>
        <Section title="Open incidents">
          {openInc.length === 0 ? <p className="text-sm text-slate-500">No open incidents.</p> : (
            <ul className="space-y-2">{openInc.map((i) => (
              <li key={i.id} className="flex items-start justify-between gap-2 text-sm"><span><strong>{i.ref}</strong> {i.title} <span className="text-slate-500">· {i.system?.ref}</span></span>
                <span className={`badge ${sevClass[i.severity]}`}>{i.severity}</span></li>))}</ul>
          )}
          <Link to="/incidents" className="mt-3 inline-block text-sm text-indigo-700 hover:underline">All incidents →</Link>
        </Section>
      </div>
      <p className="text-xs text-slate-500">Tier colours: {TIERS.map((t) => <span key={t} className={`badge mr-1 ${tierClass[t]}`}>{t}</span>)}</p>
    </>
  )
}
