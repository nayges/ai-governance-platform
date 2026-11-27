# API guide

Interactive OpenAPI: `http://127.0.0.1:8230/docs` (local) — committed copy: [openapi.json](openapi.json).

## Authentication
- Demo: `X-Demo-User: u-sofia` (any seeded persona id; see `GET /api/meta`).
- Production: `X-API-Key: <personal key>` or `Authorization: Bearer <OIDC token>`.

## Errors
`{"detail": "...", "issues": [...]}`. Gate failures return **409** with one issue per failing gate (`gate`, `control_id`, `detail`). Validation errors return **422** with field locations but without echoing values. Permissions **403**, auth **401**, DB down / production without auth config **503**, rate limit **429**, body too large **413**.

## Idempotency
`POST /api/systems`, `POST /api/evidence`, `POST /api/incidents` accept `Idempotency-Key`. Same key + same body → stored response with `Idempotent-Replay: true`; same key + different body → 422.

## Core flow (brief routes)
```bash
H='-H X-Demo-User:u-lena -H Content-Type:application/json'
# 1. register
curl -s $H -X POST localhost:8230/api/systems -H 'Idempotency-Key: 7f1c…' \
  -d '{"name":"Broker Email Triage","description":"Classifies broker emails.","purpose":"Route emails; staff read all.","business_unit":"Broker Services","model_type":"Text classifier","deployment_status":"proposed"}'
# 2. assess (submit=true computes tier, risks and control mapping)
curl -s $H -X POST localhost:8230/api/assessments -d '{"system_id":"<id>","answers":{"q_decision":"internal_productivity", "...":"..."},"submit":true}'
# 3. request review
curl -s $H -X POST localhost:8230/api/reviews -d '{"system_id":"<id>","kind":"initial"}'
# 4. reviewer decides
curl -s -H X-Demo-User:u-sofia -H Content-Type:application/json -X POST localhost:8230/api/reviews/<review id>/approve -d '{"note":"All gates pass."}'
# 5. auditor exports
curl -s -H X-Demo-User:u-jordan 'localhost:8230/api/audit/export?format=jsonl' -o audit.jsonl
curl -s -H X-Demo-User:u-jordan 'localhost:8230/api/audit/export/manifest?format=jsonl' -o audit.jsonl.manifest.json
python backend/scripts/verify_export.py audit.jsonl
```
Export response headers: `X-Export-SHA256`, `X-Chain-Head`, `X-Chain-Valid`, `X-Event-Count`.

## Endpoint list
| Method & path | Who | Purpose |
|---|---|---|
| GET /api/health, /api/meta | anyone | liveness; mode, personas (demo), disclaimers |
| GET /api/me, /api/users | any role | caller; directory |
| POST /api/demo/seed | admin, demo only | load the fictional scenario |
| GET /api/dashboard | any role | metrics with method, numerator, denominator, n |
| GET /api/reminders · POST /api/reminders/run | any · admin | due/overdue reviews; open periodic reviews (in-app) |
| GET/POST /api/systems · GET/PATCH /api/systems/{id} | any · owner/admin | inventory |
| GET /api/questionnaire, /api/risk-catalog · POST /api/assessments/preview | any | questionnaire, risk templates, score preview |
| POST /api/assessments · GET /api/assessments/{id} · GET /api/systems/{id}/assessments | owner/admin · any | save/submit, history |
| POST /api/risks/{id}/accept | reviewer (not owner) | accept residual risk with rationale |
| GET /api/controls · PATCH /api/system-controls/{id} | any · owner/admin | catalogue; implement / N/A |
| GET/POST /api/evidence · POST /api/evidence/{id}/accept\|reject | any · owner/admin · reviewer (not submitter) | evidence register |
| GET/POST /api/reviews · GET /api/reviews/{id} · POST …/approve\|reject\|request-changes | any · owner/admin · reviewer (not owner/requester) | reviews |
| GET/POST /api/incidents · POST /api/incidents/{id}/status | any · not auditor · investigating: owner/reviewer/admin, resolve: reviewer/admin | incidents |
| GET /api/policies · GET /api/policies/{key}/render | any | policy templates |
| GET /api/audit/events, /api/audit/verify · GET /api/audit/export, /export/manifest | any · auditor/admin | audit trail |
