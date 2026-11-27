export type Role = 'admin' | 'owner' | 'reviewer' | 'auditor'
export type Tier = 'low' | 'medium' | 'high' | 'unacceptable'

export interface User { id: string; name: string; email: string; role: Role; title: string | null }
export interface Meta {
  app_name: string; mode: 'demo' | 'production'; oidc_enabled: boolean; personas: User[]; questionnaire_version: string
  external_notifications: string; audit_export_signed: boolean; disclaimer: string; data_notice: string | null
}
export interface AISystem {
  id: string; ref: string; name: string; description: string; purpose: string; business_unit: string; owner_id: string
  owner: User; vendor: string | null; model_type: string; deployment_status: string; approval_status: string
  risk_tier: Tier | null; risk_score: string | null; last_approved_at: string | null; next_review_due: string | null
  created_at: string; updated_at: string
}
export interface ScoreRow { question: string; text: string; category: string; answer: string | null; answer_label: string | null; points: number; max_points: number }
export interface Breakdown { points: number; max_points: number; flags: { question: string; flag: string; answer: string }[]; rows: ScoreRow[]; formula: string; thresholds: { high: number; medium: number }; categories: Record<string, { points: number; max: number }> }
export interface Assessment {
  id: string; system_id: string; questionnaire_version: string; status: 'draft' | 'submitted'; answers: Record<string, string>
  answered_count: number; question_count: number; score: string | null; tier: Tier | null; breakdown: Breakdown | null
  submitted_by: string | null; submitted_at: string | null; created_at: string
}
export interface Preview extends Breakdown { score: number; tier: Tier; answered: number; question_count: number; complete: boolean; triggered_risks: { key: string; title: string; triggered_by: { question: string; answer: string }[] }[] }
export interface Option { value: string; label: string; points: number; flag?: string }
export interface Question { id: string; category: string; text: string; options: Option[] }
export interface Questionnaire { version: string; title: string; _note: string; tier_thresholds: { high: number; medium: number }; questions: Question[] }
export interface Risk {
  id: string; key: string; title: string; category: string; likelihood: number; impact: number; inherent_score: number
  residual_score: string; mitigating_controls: string[]; triggered_by: { question: string; answer: string }[]; status: string
  source: string; accepted_by: string | null; acceptance_rationale: string | null
}
export interface Control { id: string; title: string; description: string; category: string; required_for_tiers: string[]; evidence_types: string[]; references: string[] }
export interface Evidence {
  id: string; system_control_id: string; evidence_type: string; title: string; location: string; sha256: string | null
  valid_until: string | null; status: 'submitted' | 'accepted' | 'rejected'; submitted_by: string; reviewed_by: string | null
  review_note: string | null; reviewed_at: string | null; created_at: string
}
export interface MappedControl {
  id: string; control: Control; status: 'planned' | 'implemented' | 'not_applicable'; justification: string | null; reasons: string[]
  applicable: boolean; required_types: string[]; satisfied_types: string[]; missing_types: string[]; expired_types: string[]; evidence: Evidence[]
}
export interface Gate { gate: string; detail: string; control_id?: string }
export interface Review {
  id: string; system_id: string; kind: string; status: string; due_date: string; requested_by: string; decided_by: string | null
  decided_at: string | null; decision_note: string | null; gate_snapshot: { issues?: Gate[] } | null; created_at: string
  system?: { id: string; ref: string; name: string; risk_tier: Tier | null; owner_id: string }; overdue?: boolean; gates?: Gate[]
}
export interface Incident {
  id: string; ref: string; system_id: string; severity: string; title: string; description: string; status: string
  occurred_at: string; reported_by: string; resolved_by: string | null; resolved_at: string | null; resolution: string | null
  system?: { id: string; ref: string; name: string }
}
export interface SystemMetrics {
  assessment_status: string; assessment_answered: number; assessment_questions: number; controls_applicable: number
  controls_implemented: number; control_coverage: number | null; evidence_required: number; evidence_satisfied: number
  evidence_completeness: number | null; missing_evidence: { control_id: string; types: string[]; expired: string[] }[]
  open_risks: number; max_residual: number; open_incidents: number; open_serious_incidents: number; review_overdue: boolean
  open_review_id: string | null; open_review_due: string | null
}
export interface SystemDetail {
  system: AISystem; metrics: SystemMetrics; assessment: Assessment | null; draft: Assessment | null; risks: Risk[]
  controls: MappedControl[]; reviews: Review[]; incidents: Incident[]; approval_gates: Gate[]; review_cadence_days: number
}
export interface PortfolioMetric { key: string; label: string; value: number | null; numerator: number; denominator: number; n_systems: number; method: string; systems?: string[] }
export interface Dashboard { as_of: string; systems: number; tiers: Record<string, number>; approval_status: Record<string, number>; metrics: PortfolioMetric[]; per_system: Record<string, SystemMetrics> }
export interface Reminder { system_id: string; ref: string; name: string; kind: string; due_date: string; days: number; review_id: string | null; owner_id: string }
export interface AuditEvent { seq: number; occurred_at: string; actor_id: string; actor_role: string; action: string; entity_type: string; entity_id: string; details: Record<string, unknown>; prev_hash: string; hash: string }
export interface Verify { valid: boolean; checked: number; events: number; first_invalid_seq: number | null; reason: string | null; head_hash: string; verified_at: string; method: string }
export interface PolicyTemplate { key: string; title: string; description: string; placeholders: string[] }
export interface PolicyRender { key: string; markdown: string; unresolved_placeholders: string[]; disclaimer: string }
