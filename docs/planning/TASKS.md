# Task register

This is the development work queue. The app’s persistent task and job state is described in [technical requirements](../technical/TECHNICAL_REQUIREMENTS.md).

| Task | State | Exit evidence |
|---|---|---|
| T-001 · Transcript and folders | Complete | [Scoped offline transcript](../transcripts/Full%20Discussion%20Transcript.html) starts at project message 069 and uses the agreed follow-up boundary. Dedicated project folders and workspace conventions are in place. |
| T-002 · Design document set | Draft complete | Primary and supporting files are cross-linked. Local link and requirement coverage checks ran. Independent design review is T-010. |
| T-003 · Local Python environment | Complete | Verified venv Python 3.13.12 and bundled pip 25.3. The environment is excluded from version control. |
| T-004 · Settle first milestone | Pending | Owner validates phase order and selects first input files or synthetic fixtures. |
| T-005 · Verify zero-cost data options | Pending | Publish provider feasibility for market prices, portfolio imports and later domains. Verify the permitted end-of-day file path and its format. Verify permission, freshness, coverage and request limits before proposing an automated source. |
| T-006 · Close initial ownership and job contracts | Pending | Agree private scopes, request idempotency, job state/lease transitions, stale-data policy, and release evidence. |
| T-007 · Review project tooling | Pending application code | Use the [project skills](../../.agents/skills/README.md) for design and review. On the first application diff, verify one shared local Code Review Graph and separate implementation and user-flow findings using the [agent workflow](AGENT_WORKFLOW.md). Evaluate only the eligible tools in the [license audit](../technical/TOOLING.md#supplied-repository-decisions) at the stage they support. |
| T-008 · Verify first end-to-end run | Pending design approval | Execute local import-to-report flow and inspect stored reports, evidence, duplicate handling, and stale-data guards. |
| T-009 · Validate follow-on phases | Pending | Resolve sources, personal media/playlist destinations, budgets and approval behaviour for each phase in the [implementation plan](IMPLEMENTATION_PLAN.md). Verify the Moctale discovery path, title links and optional metadata sources. Exercise the Phase 5 screen, Keep confirmation, optional Discard reasons and private learning. Evaluate the open AI model choice before adding a dependency. |
| T-010 · Independent design review | Pending | Challenge the initial baseline against ownership, data privacy, zero-cost operation, task recovery, and user journeys. Record accepted changes in the decision register. |
| T-011 · Testing and versioning | Draft complete | [Testing plan](TESTING.md) and [versioning policy](VERSIONING.md) are linked and mapped to the initial milestone. Application test and release evidence begins with implementation. |

Update status and add a result pointer only after the described evidence exists. Track missing decisions and dependencies in the [decision register](../architecture/DECISIONS.md).
