# Portfolio notes

**Repository description:** Responsible-AI governance workflow: AI system inventory, transparent risk scoring, control mapping, evidence register, gated approvals with separation of duties, incidents, review reminders and a hash-chained audit trail. FastAPI + React + PostgreSQL. Fictional demo data.

**Topics:** `ai-governance`, `responsible-ai`, `risk-management`, `audit-log`, `compliance-workflow`, `fastapi`, `react`, `postgresql`, `typescript`, `sqlalchemy`, `playwright`, `oidc`

## Resume bullets (truthful)
- Built a full-stack AI-governance workflow (FastAPI, PostgreSQL, React/TypeScript) covering inventory, transparent risk scoring, control mapping, evidence review and gated approvals, with separation of duties enforced in both the service layer and database constraints.
- Implemented a tamper-evident, append-only audit log (SHA-256 hash chain, DB trigger, signed export manifests) plus a stdlib-only offline verifier, checked in CI by a job that rejects a deliberately tampered export.
- Delivered with 51 backend tests (94 % coverage), 9 Playwright end-to-end tests and a GitHub Actions pipeline (tests, lint/build, e2e, audit-integrity demo, gitleaks) on a 15-system fictional scenario.
