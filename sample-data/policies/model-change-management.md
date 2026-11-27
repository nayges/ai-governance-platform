---
title: Model change management
description: What counts as a material change and what must happen before release.
---
# Model change management — {{system.name}} ({{system.ref}})

> TEMPLATE generated on {{generated_on}} for {{organisation}}. **Not legal advice.**

## Material changes (re-assessment required)
- New model version or vendor model update that changes outputs
- New data sources, features or populations
- New purpose, users or decision scope
- Removal of a human review step

## Before release
1. Update the risk questionnaire; the platform recomputes the tier ({{system.tier}} today) and control mapping.
2. Re-run the evaluations required by the mapped controls and register the evidence.
3. Request a change review; a reviewer other than the owner ({{system.owner}}) approves.

## Mapped controls today
{{controls_list}}
