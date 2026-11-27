import { api } from '../api'
import { Badge, ErrorBox, Loading, PageHeader } from '../components/ui'
import { useLoad } from '../state'

export default function Controls() {
  const c = useLoad(() => api.controls(), [])
  return (
    <>
      <PageHeader title="Control library" subtitle="Controls are mapped to systems by risk tier and by triggered risk. References are informative cross-references to public frameworks, not certification claims." />
      {c.loading && !c.data ? <Loading /> : c.error ? <ErrorBox message={c.error} /> : (
        <div className="grid gap-4 md:grid-cols-2" data-testid="control-library">{c.data!.map((x) => (
          <article key={x.id} className="card">
            <div className="flex items-start justify-between gap-2"><h3 className="font-semibold">{x.id} · {x.title}</h3><Badge text={x.category} /></div>
            <p className="mt-2 text-sm text-slate-600">{x.description}</p>
            <p className="mt-2 text-xs"><strong>Required for tiers:</strong> {x.required_for_tiers.length ? x.required_for_tiers.join(', ') : 'only when a mitigated risk is triggered'}</p>
            <p className="text-xs"><strong>Evidence:</strong> {x.evidence_types.join(', ')}</p>
            <p className="text-xs text-slate-500"><strong>References:</strong> {x.references.join('; ')}</p>
          </article>))}</div>
      )}
    </>
  )
}
