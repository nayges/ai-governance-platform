import type {
  AISystem, Assessment, AuditEvent, Control, Dashboard, Evidence, Incident, Meta, PolicyRender, PolicyTemplate, Preview,
  Questionnaire, Reminder, Review, Risk, SystemDetail, User, Verify,
} from './types'

export class ApiError extends Error {
  status: number
  issues: { gate?: string; detail: string; control_id?: string }[]
  constructor(status: number, message: string, issues: ApiError['issues'] = []) { super(message); this.status = status; this.issues = issues }
}

export const PERSONA_KEY = 'governance_persona'
export const API_KEY = 'governance_api_key'
export const persona = () => localStorage.getItem(PERSONA_KEY) ?? 'u-avery'

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { 'X-Demo-User': persona() }
  if (init.body) headers['Content-Type'] = 'application/json'
  const key = sessionStorage.getItem(API_KEY)
  if (key) headers['X-API-Key'] = key
  let res: Response
  try {
    res = await fetch(path, { ...init, headers: { ...headers, ...(init.headers as Record<string, string>) } })
  } catch {
    throw new ApiError(0, 'Cannot reach the API server. Is the backend running?')
  }
  if (!res.ok) {
    let body: { detail?: string; issues?: ApiError['issues'] | string[]; errors?: { loc: string[]; msg: string }[] } = {}
    try { body = await res.json() } catch { /* non-JSON error */ }
    const detail = body.errors?.length ? `${body.detail}: ${body.errors.map((e) => `${e.loc.slice(1).join('.')} ${e.msg}`).join('; ')}` : body.detail
    const issues = (body.issues ?? []).map((i) => (typeof i === 'string' ? { detail: i } : i))
    throw new ApiError(res.status, detail ?? `Request failed (${res.status})`, issues)
  }
  return res.json() as Promise<T>
}

const send = <T>(method: string, path: string, body: unknown = {}, headers: Record<string, string> = {}) =>
  request<T>(path, { method, body: JSON.stringify(body), headers })
const qs = (p: Record<string, string | undefined>) =>
  new URLSearchParams(Object.entries(p).filter(([, v]) => v) as [string, string][]).toString()

export const api = {
  meta: () => request<Meta>('/api/meta'),
  me: () => request<User>('/api/me'),
  users: () => request<User[]>('/api/users'),
  seed: () => send<{ created: boolean }>('POST', '/api/demo/seed'),
  dashboard: () => request<Dashboard>('/api/dashboard'),
  reminders: () => request<{ as_of: string; window_days: number; items: Reminder[] }>('/api/reminders'),
  runReminders: () => send<{ reviews_opened: unknown[]; external_notifications_sent: number }>('POST', '/api/reminders/run'),
  systems: (p: Record<string, string | undefined> = {}) => request<AISystem[]>(`/api/systems?${qs(p)}`),
  system: (id: string) => request<SystemDetail>(`/api/systems/${id}`),
  createSystem: (body: unknown, key: string) => send<AISystem>('POST', '/api/systems', body, { 'Idempotency-Key': key }),
  questionnaire: () => request<Questionnaire>('/api/questionnaire'),
  preview: (answers: Record<string, string>) => send<Preview>('POST', '/api/assessments/preview', { answers }),
  saveAssessment: (system_id: string, answers: Record<string, string>, submit: boolean) =>
    send<Assessment>('POST', '/api/assessments', { system_id, answers, submit }),
  updateControl: (id: string, status: string, justification?: string) => send<unknown>('PATCH', `/api/system-controls/${id}`, { status, justification: justification || null }),
  controls: () => request<Control[]>('/api/controls'),
  submitEvidence: (body: unknown) => send<Evidence>('POST', '/api/evidence', body),
  decideEvidence: (id: string, accept: boolean, note?: string) => send<Evidence>('POST', `/api/evidence/${id}/${accept ? 'accept' : 'reject'}`, { note: note || null }),
  acceptRisk: (id: string, rationale: string) => send<Risk>('POST', `/api/risks/${id}/accept`, { rationale }),
  reviews: (status?: string) => request<Review[]>(`/api/reviews?${qs({ status })}`),
  requestReview: (system_id: string, kind: string) => send<Review>('POST', '/api/reviews', { system_id, kind }),
  decide: (id: string, action: 'approve' | 'reject' | 'request-changes', note: string) => send<Review>('POST', `/api/reviews/${id}/${action}`, { note: note || null }),
  incidents: (status?: string) => request<Incident[]>(`/api/incidents?${qs({ status })}`),
  reportIncident: (body: unknown) => send<Incident>('POST', '/api/incidents', body),
  incidentStatus: (id: string, status: string, resolution?: string) => send<Incident>('POST', `/api/incidents/${id}/status`, { status, resolution: resolution || null }),
  policies: () => request<PolicyTemplate[]>('/api/policies'),
  renderPolicy: (key: string, system_id: string) => request<PolicyRender>(`/api/policies/${key}/render?${qs({ system_id })}`),
  auditEvents: (p: Record<string, string | undefined> = {}) => request<AuditEvent[]>(`/api/audit/events?${qs(p)}`),
  verify: () => request<Verify>('/api/audit/verify'),
  async exportAudit(format: 'jsonl' | 'csv') {
    const key = sessionStorage.getItem(API_KEY)
    const res = await fetch(`/api/audit/export?format=${format}`, { headers: { 'X-Demo-User': persona(), ...(key ? { 'X-API-Key': key } : {}) } })
    if (!res.ok) {
      let detail = `Export failed (${res.status})`
      try { detail = (await res.json()).detail ?? detail } catch { /* ignore */ }
      throw new ApiError(res.status, detail)
    }
    return { blob: await res.blob(), sha256: res.headers.get('X-Export-SHA256') ?? '', head: res.headers.get('X-Chain-Head') ?? '', valid: res.headers.get('X-Chain-Valid') === 'true', count: Number(res.headers.get('X-Event-Count') ?? 0) }
  },
}
