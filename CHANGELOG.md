# Changelog

## 1.0.0 — 2026-11-27
- AI system inventory, versioned risk questionnaire with transparent scoring and live preview.
- Risk register with inherent / residual scores and reviewer acceptance.
- Control catalogue (16 controls) and automatic control mapping; evidence register with four-eyes review and expiry.
- Review workflow (initial, periodic, incident) with six approval gates and separation of duties (service + database).
- Incident tracking; high/critical incidents open an incident review and block approval.
- Periodic review cadence by tier, in-app reminders and `reminders/run`.
- Hash-chained append-only audit log; JSONL/CSV exports with manifest and optional HMAC; offline verifier.
- Policy templates with placeholders and disclaimer.
- Demo mode with fictional personas and a 15-system fictional scenario; API keys and optional OIDC for production.
- pytest (51), Playwright (9), GitHub Actions CI with audit-integrity and secret-scan jobs.
