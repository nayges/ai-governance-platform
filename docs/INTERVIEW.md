# Interview guide

How to talk about this project honestly. It was built with heavy AI assistance (see [PORTFOLIO.md](PORTFOLIO.md)); present it as a system you specified, reviewed, tested and can explain, not as code you typed alone.

## Design choices and trade-offs
**Why computed tiers instead of a dropdown?** A chosen tier is an opinion; a computed one can be challenged question by question. Trade-off: a 12-question additive model is crude, so the docs call it an internal triage aid, not a legal classification, and keep the weights in a versioned JSON file that governance can change.

**Why gates instead of a checklist?** A checklist can be ticked without the facts being true. Each gate is a query over records (controls implemented, evidence accepted and unexpired, incidents closed, risks accepted). Trade-off: approvals can be blocked by stale data; the UI lists every failing gate so the fix is obvious.

**Why enforce separation of duties in the database as well?** Service checks give good error messages; CHECK constraints (`decided_by <> requested_by`, `reviewed_by <> submitted_by`) still hold if someone bypasses the API or introduces a bug. Owner-cannot-approve is service-level only, because it needs a join.

**Why a hash chain and not just an audit table?** An ordinary table can be edited silently. The chain makes edits and deletions detectable, the trigger blocks them in normal operation, and exports can be verified offline. Trade-off: a DB superuser can rewrite the whole chain; that is detectable only against an external copy of the head hash, which the docs say plainly. Appends serialise on an advisory lock (~1,460 events/s locally), acceptable for governance-scale write volumes.

**Why is evidence a reference, not an upload?** File storage brings malware scanning, retention and access-control problems that would dominate the project. A URL or document ID plus an optional SHA-256 still lets a reviewer check what they accepted. It is listed as a limitation.

**Why does the role come from the database, not the OIDC token?** Group claims vary by provider and are easy to misconfigure into privilege escalation. Identity comes from the IdP; authorization stays in the governance system. OIDC was tested only with a mocked JWKS.

**Why demo personas with no login?** A reviewer of the portfolio should be able to see role separation in 30 seconds. The cost is that demo mode must never be network-exposed; compose binds 127.0.0.1, and production mode fails closed without credentials.

**Why no email reminders or n8n?** The brief requires explicit approval for external messages. Reminders are in-app records; an outbound adapter would need an approval step and was out of scope.

## Questions you might get
- *How do you know the metrics are right?* `test_seeded_scenario.py` pins every metric value for the seeded portfolio, and the formulas are shown in the UI.
- *What happens when two reviewers approve at once?* One open review per system is a partial unique index; the decision updates the row in one transaction; the second gets "Review is already approved" (409).
- *What breaks first at scale?* The dashboard recomputes metrics per request (52 ms p50 at 15 systems); caching or materialised views would be next.
- *What would you change for production?* Real IdP integration test, external anchoring of the audit head, shared rate limiter, evidence storage, user management with approval for role changes.
