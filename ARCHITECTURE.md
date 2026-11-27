# Architecture

## Workflow
```mermaid
flowchart LR
  A[Inventory<br/>register AI system] --> B[Assessment<br/>12-question questionnaire]
  B -->|score, tier, triggered risks| C[Control mapping<br/>tier-required ∪ risk mitigations]
  C --> D[Evidence<br/>owner registers, reviewer accepts]
  D --> E[Review<br/>gates + separation of duties]
  E -->|approved: next review = today + cadence| F[Monitoring<br/>incidents, expiry, reminders]
  F -->|high/critical incident| E
  F -->|periodic review due| E
  F -->|re-assessment| B
  B & C & D & E & F -.->|every change| L[(Hash-chained audit log)]
```

## Components
```mermaid
flowchart TB
  subgraph Browser["Browser (untrusted)"]
    SPA[React 19 SPA<br/>Vite, Tailwind, Recharts]
  end
  subgraph Server["Server (trusted)"]
    NG[nginx: static files, CSP, /api proxy, 1 MB body cap]
    MW[FastAPI middleware: rate limit, body limit, security headers]
    AUTH[current_actor: demo persona / API key / OIDC]
    R[Routers: systems, assessments, controls, evidence, reviews, incidents, policies, audit]
    S[Services: scoring, governance gates, audit, policies, idempotency, seed]
  end
  DB[(PostgreSQL<br/>constraints, partial unique indexes,<br/>append-only trigger)]
  IDP[OIDC provider JWKS<br/>optional, external]
  SPA --> NG --> MW --> AUTH --> R --> S --> DB
  AUTH -. httpx, 5 s timeout, 3 attempts, cached .-> IDP
```

- **Backend** — FastAPI 0.115, SQLAlchemy 2, Alembic, psycopg 3, pydantic 2. Routers are thin; all rules live in `backend/app/services/`. Every mutating request runs in one transaction: the change, its audit event and (if an Idempotency-Key was sent) the stored response commit together or not at all.
- **Scoring** (`services/scoring.py`) — pure functions over the questionnaire JSON; same code for the live preview and for submissions.
- **Governance** (`services/governance.py`) — control mapping, residual risk, approval gates, separation of duties, reminders, metrics.
- **Audit** (`services/audit.py`) — append under a transaction-scoped advisory lock, so the chain stays linear under concurrent writers; verification and exports.
- **Frontend** — React SPA; persona switcher in demo mode; every page has loading, error and empty states.

## Data model
| Entity | Key constraints |
|---|---|
| `users` | role ∈ {admin, owner, reviewer, auditor}; unique email |
| `ai_systems` | unique `ref` (SYS-NNN); FK owner; tier / approval status enums |
| `assessments` | partial unique index: at most one **draft** per system; questionnaire version recorded |
| `risks` | likelihood, impact 1–5; inherent = L×I; residual recomputed; acceptance needs reviewer + rationale |
| `controls`, `system_controls` | unique (system, control); not-applicable requires justification |
| `evidence` | CHECK `reviewed_by <> submitted_by` (four-eyes); location must be https URL or document reference |
| `reviews` | partial unique index: one **open** review per system; CHECK `decided_by <> requested_by` |
| `incidents` | unique `ref` (INC-NNN); resolution required to resolve |
| `audit_events` | `seq` primary key; `prev_hash`, `hash`; trigger rejects UPDATE and DELETE |
| `idempotency_keys` | unique (actor, endpoint, key); request hash; stored response |

## Rules
- **Score** = 100 × points ÷ 44 (12 questions). Tier: high ≥ 40, medium ≥ 20, else low; any "potentially prohibited practice" flag ⇒ `unacceptable`.
- **Residual risk** = inherent × (1 − 0.7 × share of the risk's mitigating controls that are implemented *and* fully evidenced).
- **Approval gates**: (1) submitted assessment on the current questionnaire version; (2) tier is not unacceptable; (3) every applicable control implemented; (4) every required evidence type accepted and unexpired; (5) no open high/critical incident; (6) every open risk with residual ≥ 12 accepted by a reviewer. The decision stores a snapshot of the gates.
- **Separation of duties**: only reviewers decide; the decider cannot be the system owner or the requester; evidence reviewer ≠ submitter; admins administer but cannot approve.
- **Cadence**: next review = approval date + 90 / 180 / 365 / 30 days (high / medium / low / unacceptable).

## Trust boundaries
1. **Browser → API.** Everything from the browser is untrusted: strict pydantic schemas (`extra="forbid"`), enum and length checks, tz-aware timestamps, URL scheme allow-list for evidence. In demo mode the `X-Demo-User` header is *trusted by design* — that is why demo mode must only be bound to localhost.
2. **API → database.** Integrity is enforced twice: in services (clear error messages) and in the schema (CHECK constraints, unique/partial indexes, trigger), so a bug or a direct SQL client cannot create a self-approval or edit history silently.
3. **API → OIDC provider (optional).** JWKS is fetched over HTTPS with a timeout and bounded retries; tokens are validated for signature, issuer, audience and expiry; only the email claim is used, and the role is looked up in the platform's own user table.
4. **Evidence references.** Evidence locations are stored, never fetched or rendered as HTML, so the platform cannot be used to pull untrusted content.
5. **Exports leaving the system.** Exports carry SHA-256 and optional HMAC so their integrity can be checked after they leave the platform.

## Failure paths
| Failure | Behaviour |
|---|---|
| Gate not met on approve | 409 with `issues[]` listing each failing gate; transaction rolled back; logged as `request_refused` |
| Separation-of-duties violation | 403/409 from the service; DB CHECK as a backstop (IntegrityError → 409) |
| Concurrent duplicate (second open review, second draft) | partial unique index → 409 |
| Retried create with same Idempotency-Key | stored response replayed (`Idempotent-Replay: true`); same key with a different body → 422 |
| Database unavailable | 503 with a generic message; no stack trace to the client |
| Production mode with no auth configured | 503 fail-closed on every protected route |
| OIDC JWKS outage | 3 attempts, then 401 "JWKS unavailable"; cached keys used while fresh |
| Invalid / expired token, unknown user | 401 |
| Audit chain broken | `verify` returns `valid=false` and the first invalid `seq`; `cli verify-audit` and `export-audit` exit 1; the UI shows the broken link |
| Oversized body / too many requests | 413 / 429 with `Retry-After` |
| Questionnaire version changed | old assessments no longer satisfy gate 1; systems show as needing re-assessment |
