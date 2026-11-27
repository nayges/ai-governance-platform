# Security

## Modes
| | Demo (`APP_MODE=demo`, default) | Production (`APP_MODE=production`) |
|---|---|---|
| Identity | `X-Demo-User` header picks a seeded **fictional** persona; no password | Personal API key (`X-API-Key`) or OIDC bearer token |
| Exposure | **Localhost only.** Docker Compose publishes on 127.0.0.1; dev servers bind 127.0.0.1 | Behind TLS and your network controls |
| Seed endpoint | Enabled (admin persona) | Disabled |
| If misconfigured | — | No keys and no OIDC ⇒ every protected route returns 503 (fail closed) |

Never expose demo mode to a network: anyone who can reach it can act as any persona.

## Authentication and authorization
- API keys: `USER_API_KEYS="user_id:key,…"`, keys ≥ 16 characters, compared in constant time; the key identifies a user, the **role comes from the database**.
- OIDC: RS256/ES256 signature, issuer, audience and expiry validated against the provider's JWKS (timeout, 3 attempts, cache). The email claim is matched to an active user. **Role or group claims in the token are ignored.** Tested with a mocked JWKS only.
- Authorization is checked in the service layer per action (owner-of-system, reviewer, auditor/admin for exports, admin for seeding). Least privilege: auditors are read-only; admins cannot approve.
- Separation of duties is also enforced by database CHECK constraints.

## Input and output handling
- Strict request schemas: unknown fields rejected, enums, length limits, tz-aware datetimes; validation errors do not echo submitted values.
- Evidence locations limited to `https://` URLs or document references; never fetched.
- CSV export neutralises spreadsheet formulas (`=`, `+`, `-`, `@`, tab, CR prefixes).
- Policy templates render as plain Markdown text in a `<pre>`; no HTML injection path.

## Platform controls
- Rate limit (sliding window per client IP, in-memory), 1 MB request body cap (API and nginx), security headers (`X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, CSP in nginx).
- Structured JSON logs with path and status only; no request bodies, tokens or keys.
- Hash-chained, append-only audit log; optional HMAC signing of export manifests (`AUDIT_EXPORT_SIGNING_KEY`).
- No external writes: the platform sends no email, chat messages or webhooks. Reminders are in-app only.

## Secrets
All secrets come from environment variables (`.env` is git-ignored; `.env.example` has placeholders only). `gitleaks` scans the full history in CI. Test-only values (`governance_ci_only`, `governance_local_dev`, fixture keys) are allow-listed in `.gitleaks.toml`.

## Known gaps
In-memory rate limiter (not shared across instances); no user-management UI; OIDC not tested against a real provider; no external anchoring of the audit head hash; no file storage or malware scanning (evidence is a reference); not penetration-tested.

## Reporting
Please open a private security advisory on the GitHub repository rather than a public issue.
