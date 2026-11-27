import { useState } from 'react'
import { api } from '../api'
import { ErrorBox, Loading, PageHeader, Section, Spinner } from '../components/ui'
import { useLoad } from '../state'
import type { PolicyRender } from '../types'

export default function Policies() {
  const tpl = useLoad(() => api.policies(), [])
  const systems = useLoad(() => api.systems(), [])
  const [key, setKey] = useState('')
  const [sys, setSys] = useState('')
  const [out, setOut] = useState<PolicyRender | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function render() {
    setBusy(true); setError('')
    try { setOut(await api.renderPolicy(key, sys)) } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  if (tpl.loading && !tpl.data) return <Loading />
  if (tpl.error) return <ErrorBox message={tpl.error} />
  return (
    <>
      <PageHeader title="Policy templates" subtitle="Starting points filled from system data. Templates are not legal advice and need review by qualified counsel." />
      <div className="grid gap-4 md:grid-cols-2">{tpl.data!.map((t) => (
        <button key={t.key} data-testid={`policy-${t.key}`} onClick={() => { setKey(t.key); setOut(null) }} className={`card text-left ${key === t.key ? 'ring-2 ring-indigo-500' : ''}`}>
          <h3 className="font-semibold">{t.title}</h3><p className="mt-1 text-sm text-slate-600">{t.description}</p>
          <p className="mt-2 text-xs text-slate-500">Placeholders: {t.placeholders.join(', ')}</p></button>))}</div>
      {key && (
        <Section title="Render for a system">
          <div className="flex flex-wrap gap-2">
            <select aria-label="System for policy" className="input max-w-md" value={sys} onChange={(e) => setSys(e.target.value)}><option value="">Organisation-wide (no system)</option>{systems.data?.map((s) => <option key={s.id} value={s.id}>{s.ref} · {s.name}</option>)}</select>
            <button className="btn-primary" disabled={busy} onClick={render} data-testid="render-policy">{busy && <Spinner />}Render</button>
          </div>
          <ErrorBox message={error} />
          {out && (
            <div className="mt-4 space-y-2">
              <p className="rounded-lg bg-amber-50 p-2 text-xs text-amber-900">{out.disclaimer}</p>
              {out.unresolved_placeholders.length > 0 && <p className="text-xs text-slate-500">Left for you to fill: {out.unresolved_placeholders.join(', ')}</p>}
              <pre data-testid="policy-output" className="max-h-[480px] overflow-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-4 text-sm dark:bg-slate-800">{out.markdown}</pre>
              <button className="btn-secondary" onClick={() => { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([out.markdown], { type: 'text/markdown' })); a.download = `${out.key}.md`; a.click() }}>Download .md</button>
            </div>
          )}
        </Section>
      )}
    </>
  )
}
