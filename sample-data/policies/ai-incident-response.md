---
title: AI incident response plan
description: Reporting, triage, containment and communication for AI incidents.
---
# AI incident response plan — {{system.name}} ({{system.ref}})

> TEMPLATE generated on {{generated_on}} for {{organisation}}. **Not legal advice.**

## What counts as an AI incident
Harmful, unfair, unsafe or materially wrong outputs; security events (e.g. prompt injection); privacy events;
vendor model changes that alter behaviour.

## Severity
| Severity | Example | Response |
|---|---|---|
| critical | Ongoing harm to customers or a legal breach | Suspend within 1 hour; notify the governance lead |
| high | Wrong information given to many customers | Contain within 1 business day; incident review |
| medium | Degraded quality with limited impact | Fix within 1 week |
| low | Near miss caught by review | Track and learn |

High and critical incidents automatically open an incident review in the platform; the system cannot be
re-approved while they are unresolved.

## Contacts
- Owner: {{system.owner}}
- Governance: [AI governance lead]
- Privacy / legal: [counsel]

## After the incident
Record root cause and resolution, update risks and controls, and re-assess if the system changed.
