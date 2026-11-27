# Case study (fictional)

> **Everything in this case study is fictional.** "Lumen Ridge Mutual", its people, systems, incidents and numbers are invented to demonstrate the software. No real organisation used this platform, and no outcome below happened in the real world.

## Situation
Lumen Ridge Mutual, an imaginary mid-sized insurer, runs 15 AI systems: claims fraud scoring, an underwriting risk model, a customer-service LLM assistant, a résumé-screening assistant, demand forecasting, a marketing copy generator, internal knowledge search and more. A board risk committee asks three questions the company cannot answer: *Which AI systems do we run? Which are high-risk, and why? Who approved them, and on what evidence?*

## What the platform does in the scenario
1. **Inventory** — all 15 systems registered with an accountable owner (Priya, Marcus, Lena, Avery).
2. **Assessment** — 13 systems assessed with the 12-question questionnaire; 2 still unassessed (one draft in progress). The scores put 5 systems in *high*, 4 *medium*, 3 *low*; one (SYS-006 Employee Sentiment Monitor, a proposal that answered "yes" to the manipulation question) is flagged *unacceptable* and cannot be approved.
3. **Controls and evidence** — controls mapped automatically: 142 applicable control slots, 115 implemented (81.0 %), 100 with accepted, unexpired evidence (70.4 %).
4. **Reviews** — 7 systems approved earlier (back-dated). Today the queue shows:
   - SYS-012 Internal Knowledge Search — every gate passes; Sofia (reviewer) approves it.
   - SYS-002 Underwriting Risk Model — blocked: the appeal-process control is not implemented and two evidence items are missing. The reviewer sees exactly what to ask for.
   - SYS-003 Customer Service Assistant — an incident review opened automatically after INC-001 (high severity: quoted a discontinued deductible).
   - SYS-005 Résumé Screening Assistant — review overdue, 13 controls missing evidence.
5. **Monitoring** — 5 systems are overdue for periodic review; reminders are shown in the app (nothing is emailed).
6. **Audit** — Jordan (auditor) verifies the 385-event hash chain and exports it with a SHA-256 manifest for the committee pack.

## What this demonstrates
- Risk tiers that can be explained question by question.
- Approvals that are impossible to "wave through": the gates are facts in the database, and the people who build a system cannot approve it.
- An audit trail an outside party can verify offline.

## What it does not demonstrate
- No legal classification or certification under the EU AI Act or any standard.
- No measured time or cost savings; any such figure would be an estimate, not a realised saving.
- No real users, real identity provider or real production deployment.
