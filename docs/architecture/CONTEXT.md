# Project context and handoff

The owner wants a production-grade private personal intelligence platform with evidence-based decisions and a **₹0/month recurring service budget** and an open-source-only project stack. The first runtime is designed for their Windows laptop. During design, use synthetic or owner-approved local data. The personal portfolio website is a separate later public phase.

## Sources of truth

| Question | Read |
|---|---|
| What was discussed verbatim? | [Scoped transcript and figures](../transcripts/Full%20Discussion%20Transcript.html) |
| What must the product do? | [PRD](../product/PRD.md) |
| What decisions were actually accepted? | [Decision register](DECISIONS.md) |
| Who owns each boundary? | [Architecture](ARCHITECTURE.md) and [system design](SYSTEM_DESIGN.md). See the [FigJam architecture board](https://www.figma.com/board/JaAaYqGa57vM9ykxWhTaLs?node-id=38-1449) for the visual view of these repository contracts. |
| How are the workflows expected to behave? | [Design](../design/DESIGN.md) and [flows](../design/FLOWS.md) |
| Which contracts and candidate tools apply? | [Database design](../technical/DATABASE_DESIGN.md), [Phase 1–2 schema](../technical/FOUNDATION_SCHEMA.md), [Phase 3–8 schema](../technical/DOMAIN_SCHEMA.md), [API contracts](../technical/API_CONTRACTS.md), [technical requirements](../technical/TECHNICAL_REQUIREMENTS.md) and [memory design](../technical/MEMORY.md) |
| How are access, recovery and model quality assessed? | [Security](../technical/SECURITY.md), [evaluation](../planning/EVALUATION.md) and [phase readiness](../planning/DESIGN_ACCEPTANCE.md#readiness-on-16-december-2026) |
| What can the owner decide now? | [One-page summary](../planning/OWNER_SUMMARY.md), [provider register](../technical/PROVIDERS.md) and [foundation dictionary](../technical/FOUNDATION_SCHEMA.md) |
| What is the next approved work? | [Implementation plan](../planning/IMPLEMENTATION_PLAN.md) and [tasks](../planning/TASKS.md) |
| What evidence and version apply? | [Testing](../planning/TESTING.md) and [versioning](../planning/VERSIONING.md) |

## Context to carry into each task

1. Read [workspace rules](../../AGENTS.md), the relevant requirement IDs, and the latest decisions before making an architectural change.
2. State the scope, expected result, allowed data, and verification the task needs. Track assumptions and evidence in the task register or the review record.
3. Keep project memory deliberately curated. Store durable decisions, contracts, and task status here. Keep private inputs and exports under the ignored `private-data/` folder and out of developer context, fixtures, review logs and code indexes. Keep credentials in OS-backed secret storage.
4. Treat the pasted research lists as inputs for evaluation. A named library or service becomes a dependency when its role is established and a decision records the result.
5. Hand work from builder to independent reviewer, and from reviewer to executed verification. Use the real results to decide whether to ship.

Product memory is described separately in [memory design](../technical/MEMORY.md). It contains the owner's authorised runtime state. These Markdown files are context for people and development agents.
