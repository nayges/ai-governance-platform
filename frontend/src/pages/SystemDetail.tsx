import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { api, ApiError } from '../api'
import { Badge, ErrorBox, GateList, Kpi, Loading, PageHeader, Section, Spinner } from '../components/ui'
import { fmtDate, fmtDateTime, label, pct, sevClass, statusClass, tierClass } from '../format'
import { useApp, useLoad } from '../state'
import type { MappedControl, Preview, Questionnaire, SystemDetail as Detail } from '../types'
import { ReviewCard } from './Reviews'

const TABS = ['overview', 'assessment', 'risks', 'controls', 'reviews', 'incidents', 'audit'] as const

export default function SystemDetail() {
  const { id = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const tab = (params.get('tab') as (typeof TABS)[number]) ?? 'overview'
  const d = useLoad(() => api.system(id), [id])
  if (d.loading && !d.data) return <Loading />
  if (d.error) return <ErrorBox message={d.error} />
  const data = d.data!
  const s = data.system
  return (
    <>
      <PageHeader title={`${s.ref} · ${s.name}`} subtitle={<span className="flex flex-wrap items-center gap-2">
        <Badge text={s.risk_tier ?? 'unassessed'} cls={tierClass[s.risk_tier ?? 'unassessed']} testId="system-tier" />
        {s.risk_score && <span>score {s.risk_score} / 100</span>}
        <Badge text={s.approval_status} cls={statusClass[s.approval_status]} testId="system-status" />
        <span>owner {s.owner.name}</span><span>· next review {fmtDate(s.next_review_due)}</span></span>} />
      <div className="flex flex-wrap gap-1 border-b border-slate-200" role="tablist">
        {TABS.map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} data-testid={`tab-${t}`} onClick={() => setParams({ tab: t })}
            className={`-mb-px border-b-2 px-3 py-2 text-sm capitalize ${tab === t ? 'border-indigo-600 font-medium text-indigo-700' : 'border-transparent text-slate-500 hover:text-slate-900'}`}>
            {t === 'controls' ? 'Controls & evidence' : t}
          </button>
        ))}
      </div>
      {tab === 'overview' && <Overview d={data} />}
      {tab === 'assessment' && <AssessmentTab d={data} onSaved={d.reload} />}
      {tab === 'risks' && <RisksTab d={data} onChange={d.reload} />}
      {tab === 'controls' && <ControlsTab d={data} onChange={d.reload} />}
      {tab === 'reviews' && <ReviewsTab d={data} onChange={d.reload} />}
      {tab === 'incidents' && <IncidentsTab d={data} />}
      {tab === 'audit' && <AuditTab id={s.id} />}
    </>
  )
}

function Overview({ d }: { d: Detail }) {
  const m = d.metrics
  return (
    <>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi testId="sys-assessment" label="Assessment" value={label(m.assessment_status)} hint={`${m.assessment_answered}/${m.assessment_questions} questions answered`} />
        <Kpi testId="sys-coverage" label="Control coverage" value={pct(m.control_coverage)} hint={`${m.controls_implemented}/${m.controls_applicable} applicable controls implemented`} />
        <Kpi testId="sys-evidence" label="Evidence completeness" value={pct(m.evidence_completeness)} hint={`${m.evidence_satisfied}/${m.evidence_required} accepted & unexpired`} />
        <Kpi label="Open risks" value={m.open_risks} hint={`max residual ${m.max_residual} / 25`} />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Purpose and context">
          <dl className="space-y-2 text-sm">
            <div><dt className="font-medium">Purpose</dt><dd className="text-slate-600">{d.system.purpose}</dd></div>
            <div><dt className="font-medium">Description</dt><dd className="text-slate-600">{d.system.description}</dd></div>
            <div className="flex flex-wrap gap-x-6"><span><strong>Model:</strong> {d.system.model_type}</span><span><strong>Vendor:</strong> {d.system.vendor ?? 'in-house'}</span>
              <span><strong>Deployment:</strong> {d.system.deployment_status}</span><span><strong>Review cadence:</strong> {d.review_cadence_days} days</span></div>
          </dl>
        </Section>
        <Section title="Approval gates" subtitle="What must hold before a reviewer can approve">
          <GateList gates={d.approval_gates} testId="system-gates" />
        </Section>
      </div>
    </>
  )
}

function AssessmentTab({ d, onSaved }: { d: Detail; onSaved: () => void }) {
  const { me } = useApp()
  const q = useLoad<Questionnaire>(() => api.questionnaire(), [])
  const [answers, setAnswers] = useState<Record<string, string>>(d.draft?.answers ?? d.assessment?.answers ?? {})
  const [preview, setPreview] = useState<Preview | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [busy, setBusy] = useState('')
  const canEdit = me?.role === 'admin' || (me?.role === 'owner' && me.id === d.system.owner_id)
  useEffect(() => {
    let alive = true
    api.preview(answers).then((p) => alive && setPreview(p)).catch(() => undefined)
    return () => { alive = false }
  }, [answers])
  async function save(submit: boolean) {
    setBusy(submit ? 'submit' : 'save'); setError(null)
    try { await api.saveAssessment(d.system.id, answers, submit); onSaved() } catch (e) { setError(e as ApiError) } finally { setBusy('') }
  }
  if (q.loading && !q.data) return <Loading />
  if (q.error) return <ErrorBox message={q.error} />
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
      <Section title={`${q.data!.title} (${q.data!.version})`} subtitle={d.assessment ? `Last submitted ${fmtDateTime(d.assessment.submitted_at)} by ${d.assessment.submitted_by}` : 'Not submitted yet'}>
        <fieldset disabled={!canEdit} className="space-y-5">
          {q.data!.questions.map((question, i) => (
            <div key={question.id} role="radiogroup" aria-labelledby={`q-${question.id}`} data-testid={`question-${question.id}`}>
              <p id={`q-${question.id}`} className="mb-2 text-sm font-medium">{i + 1}. {question.text} <span className="text-xs font-normal text-slate-500">({question.category})</span></p>
              <div className="grid gap-1.5 sm:grid-cols-3">
                {question.options.map((o) => (
                  <label key={o.value} className={`flex cursor-pointer items-start gap-2 rounded-lg border p-2 text-sm ${answers[question.id] === o.value ? 'border-indigo-500 bg-indigo-50' : 'border-slate-200'}`}>
                    <input type="radio" name={question.id} value={o.value} checked={answers[question.id] === o.value} onChange={() => setAnswers({ ...answers, [question.id]: o.value })} className="mt-0.5" />
                    <span>{o.label}<span className="block text-xs text-slate-500">{o.points} pts{o.flag ? ' · flags potentially prohibited practice' : ''}</span></span>
                  </label>
                ))}
              </div>
            </div>
          ))}
        </fieldset>
        {canEdit ? (
          <div className="mt-6 flex flex-wrap gap-2">
            <button className="btn-secondary" data-testid="save-draft" disabled={!!busy} onClick={() => save(false)}>{busy === 'save' && <Spinner />}Save draft</button>
            <button className="btn-primary" data-testid="submit-assessment" disabled={!!busy} onClick={() => save(true)}>{busy === 'submit' && <Spinner />}Submit assessment</button>
          </div>
        ) : <p className="mt-4 text-xs text-slate-500">Read-only: only the owner or an admin can edit the assessment.</p>}
        {error && <div className="mt-3" data-testid="assessment-error"><ErrorBox message={`${error.message}${error.issues.length ? `: ${error.issues.map((x) => x.detail).join(', ')}` : ''}`} /></div>}
      </Section>
      <aside className="space-y-4 lg:sticky lg:top-20 lg:self-start">
        <Section title="Live score (transparent)">
          {preview && (
            <div data-testid="score-preview" className="space-y-3 text-sm">
              <div className="flex items-baseline gap-3"><span className="text-3xl font-bold">{preview.score}</span><Badge text={preview.tier} cls={tierClass[preview.tier]} /></div>
              <p className="text-xs text-slate-500">{preview.formula}</p>
              <p className="text-xs">{preview.answered}/{preview.question_count} answered{!preview.complete && ' · tier is provisional until all questions are answered'}</p>
              {preview.flags.length > 0 && <div className="rounded-lg bg-rose-50 p-2 text-xs text-rose-800">Potentially prohibited practice indicator: {preview.flags.map((f) => f.answer).join('; ')}. Requires legal review; cannot be approved.</div>}
              <table className="w-full text-xs"><tbody>{preview.rows.filter((r) => r.points > 0).map((r) => <tr key={r.question}><td className="py-0.5 pr-2">{r.question}</td><td className="text-right">{r.points}/{r.max_points}</td></tr>)}</tbody></table>
              <div><p className="mb-1 font-medium">Risks this answer set triggers</p>
                <ul className="list-disc pl-4 text-xs">{preview.triggered_risks.map((t) => <li key={t.key}>{t.key}: {t.title}</li>)}{preview.triggered_risks.length === 0 && <li>none</li>}</ul></div>
            </div>
          )}
        </Section>
      </aside>
    </div>
  )
}

function RisksTab({ d, onChange }: { d: Detail; onChange: () => void }) {
  const { me } = useApp()
  const [rationale, setRationale] = useState<Record<string, string>>({})
  const [error, setError] = useState('')
  if (!d.risks.length) return <Section title="Risk register"><p className="text-sm text-slate-500">No risks yet — submit the risk assessment to generate them.</p></Section>
  return (
    <Section title="Risk register" subtitle="Inherent = likelihood × impact (1–25). Residual = inherent × (1 − 0.7 × share of mitigating controls implemented and evidenced).">
      <ErrorBox message={error} />
      <div className="overflow-x-auto"><table className="w-full min-w-[720px] text-sm" data-testid="risks-table">
        <thead className="text-left text-xs uppercase text-slate-500"><tr><th className="py-1">Risk</th><th>L×I</th><th>Inherent</th><th>Residual</th><th>Mitigations</th><th>Status</th><th></th></tr></thead>
        <tbody className="divide-y divide-slate-100">{d.risks.map((r) => (
          <tr key={r.id} className="align-top"><td className="py-2"><strong>{r.key}</strong> {r.title}<div className="text-xs text-slate-500">triggered by {r.triggered_by.map((t) => `${t.question} = “${t.answer}”`).join('; ') || r.source}</div></td>
            <td>{r.likelihood}×{r.impact}</td><td>{r.inherent_score}</td><td className={Number(r.residual_score) >= 12 ? 'font-semibold text-rose-700' : ''}>{r.residual_score}</td>
            <td className="text-xs">{r.mitigating_controls.join(', ')}</td><td><Badge text={r.status} cls={statusClass[r.status]} />{r.acceptance_rationale && <div className="text-xs text-slate-500">{r.accepted_by}: {r.acceptance_rationale}</div>}</td>
            <td>{me?.role === 'reviewer' && r.status === 'open' && me.id !== d.system.owner_id && (
              <div className="flex flex-col gap-1"><input aria-label={`Acceptance rationale for ${r.key}`} className="input py-1 text-xs" placeholder="Rationale (≥ 20 chars)" value={rationale[r.id] ?? ''} onChange={(e) => setRationale({ ...rationale, [r.id]: e.target.value })} />
                <button className="btn-secondary px-2 py-1 text-xs" onClick={async () => { setError(''); try { await api.acceptRisk(r.id, rationale[r.id] ?? ''); onChange() } catch (e) { setError((e as Error).message) } }}>Accept risk</button></div>)}</td></tr>
        ))}</tbody></table></div>
    </Section>
  )
}

function ControlsTab({ d, onChange }: { d: Detail; onChange: () => void }) {
  if (!d.controls.length) return <Section title="Control mapping"><p className="text-sm text-slate-500">Controls are mapped automatically when the assessment is submitted (by tier and by triggered risk).</p></Section>
  return (
    <Section title="Control mapping & evidence register" subtitle="Framework references are informative cross-references, not compliance claims.">
      <div className="space-y-4">{d.controls.map((c) => <ControlRow key={c.id} c={c} d={d} onChange={onChange} />)}</div>
    </Section>
  )
}

function ControlRow({ c, d, onChange }: { c: MappedControl; d: Detail; onChange: () => void }) {
  const { me } = useApp()
  const isOwner = me?.role === 'admin' || (me?.role === 'owner' && me.id === d.system.owner_id)
  const [error, setError] = useState('')
  const [form, setForm] = useState({ evidence_type: c.required_types[0] ?? '', title: '', location: '', valid_until: '' })
  const [na, setNa] = useState(c.justification ?? '')
  const [note, setNote] = useState('')
  const run = async (fn: () => Promise<unknown>) => { setError(''); try { await fn(); onChange() } catch (e) { setError((e as Error).message) } }
  return (
    <div className="rounded-lg border border-slate-200 p-4" data-testid={`control-${c.control.id}`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div><strong>{c.control.id}</strong> {c.control.title}
          <div className="text-xs text-slate-500">{c.reasons.length ? c.reasons.join(' · ') : 'no longer required'} · refs: {c.control.references.join('; ')}</div></div>
        <div className="flex gap-1"><Badge text={c.status} cls={statusClass[c.status]} testId="control-status" />
          <Badge text={c.status === 'not_applicable' ? 'n/a' : c.missing_types.length ? (c.expired_types.length ? 'evidence expired' : 'evidence missing') : 'evidenced'} cls={c.status === 'not_applicable' ? 'bg-slate-100 text-slate-600' : c.missing_types.length ? 'bg-rose-100 text-rose-800' : 'bg-emerald-100 text-emerald-800'} testId="evidence-state" /></div>
      </div>
      {c.justification && <p className="mt-1 text-xs text-slate-600">N/A justification: {c.justification}</p>}
      {c.evidence.length > 0 && (
        <ul className="mt-2 space-y-1 text-sm">{c.evidence.map((e) => (
          <li key={e.id} className="flex flex-wrap items-center gap-2"><Badge text={e.status} cls={statusClass[e.status]} /><span>{e.title}</span>
            <span className="text-xs text-slate-500">{e.location} · by {e.submitted_by}{e.valid_until && ` · valid until ${fmtDate(e.valid_until)}`}{e.reviewed_by && ` · reviewed by ${e.reviewed_by}`}{e.review_note && ` — ${e.review_note}`}</span>
            {e.status === 'submitted' && me?.role === 'reviewer' && me.id !== e.submitted_by && (
              <span className="flex gap-1"><input aria-label="Review note" className="input py-0.5 text-xs" placeholder="note (reject: ≥ 10 chars)" value={note} onChange={(ev) => setNote(ev.target.value)} />
                <button className="btn-secondary px-2 py-0.5 text-xs" data-testid="accept-evidence" onClick={() => run(() => api.decideEvidence(e.id, true, note))}>Accept</button>
                <button className="btn-secondary px-2 py-0.5 text-xs" onClick={() => run(() => api.decideEvidence(e.id, false, note))}>Reject</button></span>)}
          </li>))}</ul>
      )}
      {isOwner && (
        <div className="mt-3 grid gap-3 lg:grid-cols-2">
          <div className="flex flex-wrap items-end gap-2">
            <button className="btn-secondary px-3 py-1 text-xs" data-testid="mark-implemented" disabled={c.status === 'implemented'} onClick={() => run(() => api.updateControl(c.id, 'implemented'))}>Mark implemented</button>
            <input aria-label="Not-applicable justification" className="input max-w-xs py-1 text-xs" placeholder="N/A justification (≥ 20 chars)" value={na} onChange={(e) => setNa(e.target.value)} />
            <button className="btn-secondary px-3 py-1 text-xs" onClick={() => run(() => api.updateControl(c.id, 'not_applicable', na))}>Mark N/A</button>
          </div>
          {c.missing_types.length > 0 && c.status !== 'not_applicable' && (
            <form className="flex flex-wrap items-end gap-2" data-testid="evidence-form" onSubmit={(e) => { e.preventDefault(); run(() => api.submitEvidence({ system_control_id: c.id, ...form, valid_until: form.valid_until || null })) }}>
              <select aria-label="Evidence type" className="input w-auto py-1 text-xs" value={form.evidence_type} onChange={(e) => setForm({ ...form, evidence_type: e.target.value })}>{c.required_types.map((t) => <option key={t}>{t}</option>)}</select>
              <input aria-label="Evidence title" required className="input max-w-[160px] py-1 text-xs" placeholder="Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
              <input aria-label="Evidence location" required className="input max-w-[220px] py-1 text-xs" placeholder="https://… or DOC-123" value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />
              <input aria-label="Valid until" type="date" className="input w-auto py-1 text-xs" value={form.valid_until} onChange={(e) => setForm({ ...form, valid_until: e.target.value })} />
              <button className="btn-primary px-3 py-1 text-xs" data-testid="submit-evidence">Register evidence</button>
            </form>
          )}
        </div>
      )}
      {error && <div className="mt-2"><ErrorBox message={error} /></div>}
    </div>
  )
}

function ReviewsTab({ d, onChange }: { d: Detail; onChange: () => void }) {
  const { me } = useApp()
  const [error, setError] = useState('')
  const canRequest = me?.role === 'admin' || (me?.role === 'owner' && me.id === d.system.owner_id)
  const open = d.reviews.find((r) => r.status === 'requested')
  return (
    <Section title="Reviews" subtitle={`Cadence for this tier: every ${d.review_cadence_days} days after approval`}
      actions={canRequest && !open && <button className="btn-primary" data-testid="request-review" onClick={async () => { setError(''); try { await api.requestReview(d.system.id, d.system.approval_status === 'approved' ? 'periodic' : 'initial'); onChange() } catch (e) { setError((e as Error).message) } }}>Request review</button>}>
      <ErrorBox message={error} />
      {d.reviews.length === 0 ? <p className="text-sm text-slate-500">No reviews yet.</p> : (
        <div className="space-y-3">{d.reviews.map((r) => <ReviewCard key={r.id} review={{ ...r, system: { id: d.system.id, ref: d.system.ref, name: d.system.name, risk_tier: d.system.risk_tier, owner_id: d.system.owner_id }, gates: r.status === 'requested' ? d.approval_gates : undefined }} onChange={onChange} />)}</div>
      )}
    </Section>
  )
}

function IncidentsTab({ d }: { d: Detail }) {
  return (
    <Section title="Incidents" actions={<Link to={`/incidents?system=${d.system.id}`} className="btn-secondary">Report incident</Link>}>
      {d.incidents.length === 0 ? <p className="text-sm text-slate-500">No incidents recorded.</p> : (
        <ul className="space-y-2">{d.incidents.map((i) => (
          <li key={i.id} className="rounded-lg border border-slate-200 p-3 text-sm"><div className="flex flex-wrap items-center gap-2"><strong>{i.ref}</strong>{i.title}<Badge text={i.severity} cls={sevClass[i.severity]} /><Badge text={i.status} cls={statusClass[i.status]} /></div>
            <p className="mt-1 text-slate-600">{i.description}</p>{i.resolution && <p className="mt-1 text-xs text-emerald-700">Resolution: {i.resolution}</p>}</li>))}</ul>
      )}
    </Section>
  )
}

function AuditTab({ id }: { id: string }) {
  const ev = useLoad(() => api.auditEvents({ entity_id: id, limit: '200' }), [id])
  if (ev.loading && !ev.data) return <Loading />
  if (ev.error) return <ErrorBox message={ev.error} />
  return (
    <Section title="Audit trail for this system" subtitle="Events recorded against the system record itself (child records appear in the global audit trail)">
      <ul className="space-y-1 text-sm">{ev.data!.map((e) => <li key={e.seq}><span className="font-mono text-xs text-slate-500">#{e.seq}</span> {fmtDateTime(e.occurred_at)} · <strong>{e.action}</strong> by {e.actor_id} ({e.actor_role})</li>)}</ul>
    </Section>
  )
}
