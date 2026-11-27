# Five-minute demo script

Start the backend and frontend (README → Setup) against an **empty** database and open http://localhost:5330. The yellow banner says *Demonstration mode*: all data is synthetic and there is no login; the persona picker in the header decides who you are.

| Time | Persona | Do | Say |
|---|---|---|---|
| 0:00 | Avery Chen — admin | Dashboard shows the empty state. Click **Load fictional demo scenario**. | "The seed replays a fictional insurer's 15 AI systems through the same service layer a user would — so every number is computed." |
| 0:40 | Avery | Point at the four metric cards; open **How these metrics are measured**. | "Each metric shows numerator, denominator and sample size. 81.0 % control coverage is 115 of 142 applicable controls over 13 assessed systems." |
| 1:10 | Avery | Reminders list and *Systems needing attention*. | "Five systems are overdue for review. Reminders are in-app only; the platform sends nothing externally." |
| 1:40 | Priya Raman — owner | Inventory → SYS-002 → **Assessment** tab. Change an answer and watch the live score. | "Tiers are computed: 100 × points ÷ 44, thresholds are in the questionnaire file. You can see which question drove the score and which risks it triggers." |
| 2:20 | Priya | **Controls & evidence** tab. | "Controls are mapped from the tier and the triggered risks. Evidence is a reference plus optional hash, and it needs a different person to accept it." |
| 2:50 | Sofia Alvarez — reviewer | **Reviews & approvals** → SYS-002 → **Approve**. | "Blocked — and it tells you exactly why: one control not implemented, two evidence items missing." |
| 3:20 | Sofia | SYS-012 → note → **Approve**. | "All six gates pass, so the reviewer can approve. Owners, requesters and even admins cannot approve — that is enforced in the database too." |
| 3:50 | Avery | Switch to Avery and open Reviews. | "Admin sees the queue but has no decision buttons." |
| 4:10 | Jordan Kim — auditor | **Audit trail** → **Verify chain** → **Export JSONL**. | "Every change is a hash-chained event; UPDATE and DELETE are blocked by a trigger. The export's SHA-256 can be checked offline with a 100-line stdlib script." |
| 4:40 | Jordan | **Policy templates** → render one for SYS-012. | "Templates fill in system data, list what's left to fill, and carry a not-legal-advice disclaimer." |
| 5:00 | — | — | "Limits: no legal certification, evidence is referenced not stored, OIDC tested with mocks only." |

Reset: `python -m app.cli reset-demo --confirm-database <db name>` (demo mode only), then reload the page.
