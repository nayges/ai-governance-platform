# AI Governance Platform

An internal workflow tool for **Responsible AI governance**: keep an inventory of AI systems, assess each one with a transparent risk questionnaire, map controls, collect evidence, run reviews with real separation of duties, track incidents, schedule periodic re-reviews and export a tamper-evident audit trail.

> **Not legal advice, not a certification.** Risk tiers are an internal triage aid. Framework references (NIST AI RMF, EU AI Act articles, ISO/IEC 42001 clauses) are *informative cross-references*. Nothing here certifies compliance with any law or standard.
>
> **Demo data is fictional.** The seeded organisation "Lumen Ridge Mutual", its 15 AI systems, 3 incidents and 7 personas are invented.

![Governance dashboard](screenshots/01-governance-dashboard.png)

## Contents
[Problem](#problem) · [Solution](#solution) · [Features](#features) · [Architecture](#architecture) · [Setup](#setup) · [Demo](#demo) · [API](#api) · [Data provenance](#data-provenance) · [Tests](#tests) · [Measured metrics](#measured-metrics) · [Security](#security) · [Limitations](#limitations) · [Roadmap](#roadmap)

## Problem
Organisations adopt AI systems faster than they can govern them. Typical symptoms: nobody has a complete list of AI systems, risk ratings are opinions in a spreadsheet, approvals happen in chat, evidence lives in someone's inbox, periodic re-reviews are forgotten, and when an auditor asks "who approved this and on what basis?" there is no reliable answer.

## Solution
One workflow, **inventory → assessment → control mapping → evidence → review → monitoring**, where every step is a database record and every change is an audit event:

- The **risk tier is computed**, not chosen: 12 questions with published points, `score = 100 × points ÷ 44`, thresholds in the questionnaire file. The UI shows the per-question breakdown live while you answer.
- **Controls follow from the assessment**: tier-required controls plus the controls that mitigate each triggered risk.
- **Approval is gated by facts**, not by a checkbox: a reviewer can only approve when the assessment is current, every applicable control is implemented with accepted, unexpired evidence, there is no open high/critical incident and every high residual risk is either mitigated or formally accepted. A blocked attempt lists exactly which gates failed.
- **Separation of duties** is enforced in the service layer *and* in database CHECK constraints.
- The **audit log is hash-chained** and append-only (a trigger rejects UPDATE/DELETE); exports carry a manifest with SHA-256 (optionally HMAC-signed) and can be verified offline with a stdlib-only script.

## Features
| Brief feature | Implementation |
|---|---|
| AI system inventory | `SYS-NNN` records with owner, purpose, business unit, vendor, model type, deployment and approval status, tier, next review date; search and tier filter |
| Risk questionnaires | Versioned JSON questionnaire (`sample-data/questionnaire.v1.json`), drafts (one draft per system, DB-enforced) and submissions; answers validated against the current version |
| Transparent risk scoring | Pure function `services/scoring.py`; live preview endpoint; per-question points, formula, thresholds; "potentially prohibited practice" flags force tier `unacceptable` (cannot be approved) |
| Control mapping | 16 controls (`sample-data/controls.json`); mapping = tier-required ∪ risk mitigations; owner marks implemented or not-applicable (justification ≥ 20 chars) |
| Evidence register | Typed evidence per control: reference (https URL or document ID) + optional SHA-256 + validity date; reviewer accepts/rejects; four-eyes (submitter ≠ reviewer, DB CHECK); expired evidence stops counting |
| Approval workflow | Initial / periodic / incident reviews; approve, reject, request changes; gates evaluated live and snapshotted on decision; one open review per system (partial unique index) |
| Incident tracking | `INC-NNN` with severity and status; high/critical automatically opens an incident review and blocks approval until resolved |
| Periodic review reminders | Cadence by tier (high 90, medium 180, low 365, unacceptable 30 days); dashboard list of overdue / due within 30 days; `POST /api/reminders/run` or `python -m app.cli reminders` — **in-app only, nothing is emailed** |
| Audit exports | JSONL or CSV (formula-injection safe) + manifest (event count, chain head, export SHA-256, optional HMAC); `verify` endpoint and offline verifier `backend/scripts/verify_export.py` |
| Policy templates | 4 Markdown templates with `{{placeholders}}` filled from system records; unresolved placeholders listed; every render carries a "not legal advice" disclaimer; nothing is published |

Also: four roles (admin, owner, reviewer, auditor), demo personas, API-key and optional OIDC auth for production, Idempotency-Key on create endpoints, rate limiting, body-size limit, security headers, structured JSON logs, dark mode, responsive layout, loading / error / empty states.

## Architecture
```mermaid
flowchart LR
  UI[React SPA] -->|/api, X-Demo-User or credentials| API[FastAPI]
  API --> SVC[Service layer: scoring, gates, separation of duties]
  SVC --> DB[(PostgreSQL: records + hash-chained audit_events)]
  API -. optional JWKS fetch .-> IDP[OIDC provider]
  CLI[CLI: migrate, seed, verify-audit, export-audit, reminders] --> SVC
```
Details, trust boundaries and failure paths: [ARCHITECTURE.md](ARCHITECTURE.md).

## Setup
Requirements: Python 3.12+, Node 22+, PostgreSQL 15+ (17 tested).

### Linux / macOS
```bash
createdb governance                                   # or use docker compose below
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://governance:governance_local_dev@localhost:5432/governance
python -m app.cli migrate
python -m app.cli seed                                # optional: the UI also has a seed button
uvicorn app.main:app --host 127.0.0.1 --port 8230
# second terminal
cd frontend && npm ci && npm run dev                  # http://localhost:5330
```

### Windows (PowerShell)
```powershell
cd backend
py -3.12 -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
$env:DATABASE_URL = "postgresql+psycopg://governance:governance_local_dev@localhost:5432/governance"
python -m app.cli migrate
python -m app.cli seed
uvicorn app.main:app --host 127.0.0.1 --port 8230
# second terminal
cd frontend; npm ci; npm run dev
```

### Docker Compose
```bash
cp .env.example .env          # set POSTGRES_PASSWORD
docker compose up --build     # UI http://127.0.0.1:8080 · API docs http://127.0.0.1:8000/docs
docker compose exec backend python -m app.cli seed
```
The compose file publishes ports on 127.0.0.1 only. *It was written for this project but not executed in the build environment (no Docker there); the same commands run in CI without Docker.*

### Configuration
All settings are environment variables; see [.env.example](.env.example). Key ones: `APP_MODE` (`demo`/`production`), `DATABASE_URL`, `USER_API_KEYS`, `OIDC_ISSUER`/`OIDC_AUDIENCE`/`OIDC_JWKS_URL`, `AUDIT_EXPORT_SIGNING_KEY`, `REVIEW_CADENCE_DAYS_*`.

## Demo
Five-minute script: [docs/DEMO.md](docs/DEMO.md). In short: open the app as **Avery (admin)** → *Load fictional demo scenario* → dashboard shows control coverage, evidence completeness, assessment completion and overdue reviews with their formulas → switch to **Sofia (reviewer)** → try to approve SYS-002 (blocked; three failing gates listed) → approve SYS-012 (all gates pass) → open a system's assessment tab to see the live score → switch to **Jordan (auditor)** → verify the audit chain and download the export.

| | |
|---|---|
| ![Blocked approval](screenshots/03-approval-blocked-by-gates.png) | ![Live risk score](screenshots/04-risk-assessment-live-score.png) |
| ![Controls & evidence](screenshots/05-controls-and-evidence.png) | ![Audit chain verified](screenshots/07-audit-chain-verified.png) |

More: `screenshots/` (empty state, inventory, risk register, policy template, mobile, dark mode). All were captured from the running app by `tests/e2e/screenshots.spec.ts`.

## API
OpenAPI is served at `/docs` and committed as [docs/openapi.json](docs/openapi.json); a guide with examples is in [docs/API.md](docs/API.md). The brief's suggested routes map to `POST /api/systems`, `POST /api/assessments`, `POST /api/reviews/{id}/approve` and `GET /api/audit/export`.

## Data provenance
Everything in `sample-data/` is synthetic and hand-written for this project: personas, questionnaire, risk catalogue, controls, the 15-system scenario and policy templates. The seed replays the scenario **through the normal service layer** (assess → map controls → evidence → reviews → decisions → incidents), so the metrics and the 385 audit events it produces are computed by the same code a user would trigger. Seed approvals use back-dated "as of" dates so the scenario has history; the audit events themselves carry the real time the seed ran. See [sample-data/README.md](sample-data/README.md).

## Tests
| Suite | Command | Result (this repo, local run) |
|---|---|---|
| Backend unit + API integration (PostgreSQL) | `TEST_DATABASE_URL=... python -m pytest --cov=backend/app` | **51 passed, 94 % line coverage** |
| Frontend lint + type-check + build | `cd frontend && npm run lint && npm run build` | passes |
| End-to-end browser (Playwright, Chromium) | `cd tests/e2e && npm ci && npx playwright test governance.spec.ts` | **9 passed** |
| Audit-integrity demo (CI job) | seed → `verify-audit` → `export-audit` → offline verify → tampered copy must fail | passes |

The e2e suite wipes its database first (`python -m app.cli reset-demo --confirm-database <name>`, refused outside demo mode or if the name does not match), so point `DATABASE_URL` at a dedicated database. What the tests cover: scoring maths and thresholds; hash-chain tamper and deletion detection (exact first broken seq); append-only trigger; CSV formula injection; every approval gate; separation-of-duties rules (owner, requester and admin cannot approve; evidence four-eyes, also at DB level); role permissions per endpoint; idempotent replays and conflicting keys; input validation; OIDC with a mocked JWKS (valid token, role claims ignored, wrong audience/issuer, expired, unknown user, malformed, JWKS caching, outage with bounded retries); fail-closed production mode; the Alembic migration matches the models with no drift, constraints and the append-only trigger exist; the seeded scenario's exact metric values; CLI exit codes.

## Measured metrics
On the seeded fictional portfolio (n = 15 systems):

| Metric | Method | Value |
|---|---|---|
| Control coverage | implemented applicable controls ÷ applicable controls, over assessed systems | 115 / 142 = **81.0 %** (n = 13) |
| Evidence completeness | required evidence items with accepted, unexpired evidence ÷ required evidence items for applicable controls, over assessed systems | 100 / 142 = **70.4 %** (n = 13) |
| Assessment completion | active (non-retired) systems with a submitted assessment on the current questionnaire ÷ active systems | 13 / 15 = **86.7 %** |
| Overdue reviews | systems whose next periodic review date has passed or whose open review is past due | **5** of 15 |

These describe synthetic data and demonstrate the arithmetic; they are not outcomes from a real organisation. Performance numbers and their limits are in [BENCHMARKS.md](BENCHMARKS.md).

## Security
Summary (details in [SECURITY.md](SECURITY.md)): demo mode has **no login** and must stay on localhost; production mode requires a personal API key or OIDC bearer token for every route except health/meta and fails closed (503) if neither is configured; roles always come from the database, never from token claims; strict input schemas (unknown fields rejected); rate limit, 1 MB body limit, security headers, CSP in nginx; structured logs without request bodies; no secrets in git (gitleaks in CI). **No external writes exist**: the platform sends no email, messages or webhooks.

## Limitations
- **No legal certification or advice.** The questionnaire and tiers are an illustrative internal model; they are not the EU AI Act's legal classification and have not been reviewed by counsel.
- Evidence is a **reference** (URL / document ID + optional hash), not a file store; the platform does not fetch or inspect the referenced document.
- OIDC is implemented but **tested only against a mocked JWKS**, not a real identity provider. There is no user-management UI; users come from the directory file / database.
- Reminders are in-app only; no email/Slack notifications. **No n8n workflow** is included (not implemented, so none is shipped).
- The hash chain detects edits, deletions and reordering; a full rewrite by someone with database superuser access is only detectable by comparing with an externally kept head hash or export manifest.
- Blocked approval attempts are logged in application logs (`request_refused`) but not written to the audit chain (the transaction is rolled back).
- The rate limiter is in-memory, per instance.
- Docker Compose was not executed in the build environment; local runs and CI used native PostgreSQL.
- Single-tenant; not load-tested beyond the local benchmark; not production-validated.

## Roadmap
Evidence file storage with malware scanning; notification adapters behind explicit approval; SSO group-to-role mapping with admin approval; questionnaire versioning UI and migration of assessments between versions; external anchoring of the audit head hash; multi-tenant isolation.

## Portfolio notes
Repository description, topics, resume bullets and the AI-assisted development note: [docs/PORTFOLIO.md](docs/PORTFOLIO.md). Interview guide: [docs/INTERVIEW.md](docs/INTERVIEW.md). Fictional case study: [CASE_STUDY.md](CASE_STUDY.md).

## License
MIT — see [LICENSE](LICENSE).
