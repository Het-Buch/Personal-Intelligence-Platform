# Architecture

**Design baseline · 14 December 2026**

[Product requirements](../product/PRD.md) · [System design](SYSTEM_DESIGN.md) · [Design](../design/DESIGN.md) · [Workflows](../design/FLOWS.md) · [Decisions](DECISIONS.md) · [Database design](../technical/DATABASE_DESIGN.md)

## 1. What exists?

The current repository is a design workspace. The proposed runtime is a local-first modular application with independent job execution and a PostgreSQL system of record. A private browser/PWA client is planned. The runtime uses open components on existing hardware, with local private processing. The owner's portfolio website is a later public application.

```mermaid
flowchart LR
    Owner[Owner]
    Client[Private client]
    API[API and access checks]
    Apps[Application workflows]
    Domain[Domain modules]
    Policy[Action policy and approvals]
    Jobs[Job runner]
    Adapters[Provider and media adapters]
    Repos[Scoped repositories]
    Database[(PostgreSQL)]
    Owner --> Client --> API --> Apps
    Apps --> Domain
    Apps --> Policy
    Apps --> Repos --> Database
    Jobs --> Apps
    Jobs --> Adapters
    Adapters --> Apps
    Policy --> Adapters
```

The first release boundary is the laptop. The laptop’s scheduled work resumes after it wakes or starts. Any later separate execution would need owner-controlled hardware, open components, and a verified data boundary.

## 2. Who owns what?

| Component | Owns |
|---|---|
| Identity and access | Accounts, sessions, owner and workspace membership, permission context, provisioning and session revocation |
| Portfolio and market data | Indian instrument identity, prices and timestamps, holdings, lots, INR cash, events and the per-stock buy cap |
| IPO | Issue lifecycle, eligibility and scoring. Any reservation uses the finance boundary rather than directly modifying an expense record. |
| Expenses | Local raw imports, reconciliation, categories, reserves, and dated cash summaries |
| Finance Commitments | Cash-effect reconciliation and scoped available-cash revisions for Investments and IPOs |
| Entertainment | Title matching and watch or listening history, evidence, permissions to modify approved destinations, preference feedback |
| Shopping, technology, career | Domain records, evidence and action proposals |
| Job runtime | Scheduling, durable job state, attempts, leases, and missed-run recovery |
| Memory and orchestration | Thread state, preference retrieval, orchestration and evidence references |
| Policy and audit | Grants, approvals, authorisation decisions, kill-switch state, action attempts and outcomes |
| Delivery | Notification templates, deduplication, delivery state and quiet hours |
| Public portfolio | Separate public content, contact handling and publication lifecycle when that phase begins |

## 3. What may depend on what?

Client → API → application layer → domain rules and declared data/service interfaces. Infrastructure implements those interfaces. Domain rules stay independent of HTTP, provider SDKs, model SDKs, UI components, and job delivery. Workflows can ask another domain for its published output. They must use that interface rather than reaching into its tables.

The client calls the API and receives authorised data. Private database credentials, raw finance/media access, and write-capable integration tokens stay behind that boundary. External content and model output enter through validation. They carry no authority to call a tool, change an owner, or grant a permission.

## 4. How does data move?

- Import request → authenticated upload or local selection → staged validation and reconciliation → confirmed database transaction → durable job → refreshed view.
- Schedule → claim job → fetch evidence through an adapter → validate freshness → calculate candidates and policy result → commit decision and notification instruction → deliver and audit.
- Expense correction → new cash summary → invalidate dependent allocations → recompute from the latest approved summary.
- Request to perform an approved external action → create proposal → owner review → verify exact approved request and current permissions → call permitted adapter → record outcome. Retry handling is defined in the [workflows](../design/FLOWS.md).

## 5. What must stay true?

1. An account's permissions are checked by the application and backed by database policy on private records. Untrusted identifiers never grant access.
2. Each domain owns its financial or preference rules. Domain decisions use versioned evidence and rule inputs.
3. Each mutation is committed once at the business boundary. Re-delivery can create additional attempts, while its externally visible effect is deduplicated or reconciled.
4. Private inputs reach only the owner and authorised components. Shared summaries carry the minimum necessary fields.
5. Historical decisions stay auditable. Conversation state, job state, domain truth, and user approval have distinct lifecycles.
6. The first workflow uses openly licensed software and has a local, zero-recurring-cost path. Unsupported or stale inputs produce an observable degraded state.
7. Architectural changes are recorded and reviewed before they become dependencies.
8. Joint stock and IPO recommendations share one allocation revision. New evidence, a changed commitment or expiry invalidates the affected plan and pending alerts.
9. Enforce the [security boundaries](../technical/SECURITY.md) at access, publication, dispatch and restore. Use only the [declared projections](../technical/API_CONTRACTS.md#permitted-cross-module-projections) for cross-domain data.

## 6. When should an agent stop?

If a requested implementation crosses an ownership boundary, requires broader permissions, spends money, changes manual trade execution, or contradicts an accepted architectural decision, stop the affected work. Identify the rule, show the impact, and propose the smallest boundary change for owner review. Keep independent permitted work moving.

The [decision register](DECISIONS.md), [project context](CONTEXT.md), and [task register](../planning/TASKS.md) provide durable context for the controller, builder, and independent reviewer.
