# Sample data (synthetic)

Everything here is invented for the demo. "Lumen Ridge Mutual" is a fictional insurer; the personas and their email addresses (`@lumenridge.example`) are fictional; evidence URLs use the reserved `.example` domain.

| File | Content |
|---|---|
| `users.json` | 7 personas: Avery Chen (admin), Priya Raman / Marcus Bell / Lena Okafor (owners), Sofia Alvarez / Tomás Novak (reviewers), Jordan Kim (auditor) |
| `questionnaire.v1.json` | 12 questions, points per option (max 44), tier thresholds (high ≥ 40, medium ≥ 20), prohibited-practice flags |
| `risk_catalog.json` | 11 risk templates: likelihood, impact, triggering answers, mitigating controls |
| `controls.json` | 16 controls: tiers that require them, evidence types, informative framework references (not compliance claims) |
| `demo_scenario.json` | 15 systems (SYS-001…015) with answers, control/evidence states, review history offsets; 3 incidents (INC-001…003) |
| `policies/*.md` | 4 policy templates with `{{placeholders}}` |

`python -m app.cli seed` (or the dashboard button in demo mode) replays the scenario through the service layer. Dates are relative to the day you seed ("assessed 30 days ago"), so overdue counts are stable; the audit events carry the actual time the seed ran. The seed only runs on an empty inventory.
