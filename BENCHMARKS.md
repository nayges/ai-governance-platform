# Benchmarks and metrics

## 1. Governance metrics (business)
Computed by `services/governance.py::portfolio_metrics` from database records; shown on the dashboard with numerator, denominator and sample size; reproducible with `python -m app.cli seed && python -m app.cli metrics`.

| Metric | Measurement method | Seeded value |
|---|---|---|
| Control coverage | Implemented applicable controls ÷ applicable controls (mapped by tier or risk, excluding justified N/A), over assessed systems | 115 / 142 = 81.0 % |
| Evidence completeness | Required evidence items with accepted and unexpired evidence ÷ required evidence items for applicable controls, over assessed systems | 100 / 142 = 70.4 % |
| Assessment completion | Active systems with a submitted assessment on the current questionnaire ÷ active systems | 13 / 15 = 86.7 % |
| Overdue reviews | Systems whose periodic review date has passed, or whose open review is past its due date, as of today | 5 (SYS-001, 003, 005, 007, 009) |

**Sample size:** n = 15 fictional systems (13 assessed). Tier mix: high 5, medium 4, low 3, unacceptable 1, unassessed 2.

**Limitations:** the portfolio is synthetic and was designed to exercise every state (missing evidence, expired evidence, overdue reviews, blocked approvals), so the percentages say nothing about real organisations. Metrics are ratios of counts with equal weight per control or evidence item; they do not weigh controls by importance. "Overdue" depends on the day the seed runs, because seed dates are relative to today. The tests pin the exact values above (`tests/backend/test_seeded_scenario.py`).

No cost savings or time savings are claimed. Any capacity estimate (e.g. hours saved per review) would be an assumption, not a measured or realised saving.

## 2. Performance (technical)
Command (wipes the target DB, refuses names without "bench"):
```bash
DATABASE_URL=postgresql+psycopg://user@host:port/governance_bench python backend/scripts/benchmark.py --n 50
```
Raw output: [docs/benchmark-results.json](docs/benchmark-results.json).

Environment: shared Linux VM, 8 vCPU Intel Xeon, Python 3.13.5, local PostgreSQL 17, in-process FastAPI `TestClient` (no network hop, single client), seeded 15-system portfolio. Run 2026-11-27.

| Operation | p50 | p95 | n |
|---|---|---|---|
| `GET /api/dashboard` (all metrics, 15 systems) | 52.0 ms | 56.9 ms | 50 |
| `GET /api/systems` | 3.8 ms | 4.9 ms | 50 |
| `GET /api/systems/{id}` (detail + live gates) | 16.8 ms | 23.4 ms | 50 |
| `POST /api/assessments/preview` | 3.4 ms | 4.9 ms | 50 |
| `POST /api/reviews/{id}/approve` blocked by gates (409, rolled back) | 7.2 ms | 9.2 ms | 50 |
| `GET /api/audit/events?limit=200` | 9.5 ms | 11.4 ms | 50 |

| Batch operation | Result |
|---|---|
| Demo seed (15 systems, 102 evidence records, 385 audit events) | 1.09 s |
| Audit append (2,000 events, advisory lock each, commit every 100) | 1.37 s ≈ 1,460 events/s |
| Full-chain verification (2,385 events) | 0.035 s ≈ 67,600 events/s |

**Limitations:** single run on a shared VM; single client, so no concurrency or contention measurement; no network, TLS or nginx in the path; the dashboard recomputes metrics per request (no caching), which is fine at this size but grows linearly with systems × controls. Append throughput is bounded by the global advisory lock by design (a linear chain).
