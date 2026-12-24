# System design

**Design candidate · Baseline 207ae5e · Private laptop deployment**

[PRD](../product/PRD.md) · [Architecture boundaries](ARCHITECTURE.md) · [Decisions](DECISIONS.md) · [Database design](../technical/DATABASE_DESIGN.md) · [API contracts](../technical/API_CONTRACTS.md) · [Acceptance](../planning/DESIGN_ACCEPTANCE.md)

The repository documents are the reviewed source of truth. The FigJam master view illustrates runtime processes, network boundaries, request paths, database access and the checks on each path. Its index links to the product modules and engineering views. [Runtime architecture](https://www.figma.com/board/JaAaYqGa57vM9ykxWhTaLs?node-id=38-1449) · [Authentication and sessions](https://www.figma.com/board/JaAaYqGa57vM9ykxWhTaLs?node-id=40-1718) · [Database relationships](https://www.figma.com/board/JaAaYqGa57vM9ykxWhTaLs?node-id=45-2515) · [Permitted data exchange](https://www.figma.com/board/JaAaYqGa57vM9ykxWhTaLs?node-id=45-2724) · [Agent runtime and memory](https://www.figma.com/board/JaAaYqGa57vM9ykxWhTaLs?node-id=45-2901) · [Verification harness](https://www.figma.com/board/JaAaYqGa57vM9ykxWhTaLs?node-id=30-1353)

## Deployable baseline

The first vertical slice consists of an owner-operated local API, a runner triggered by Windows Task Scheduler, private local storage and one PostgreSQL primary. A same-origin browser client joins when a phase requires screens. API, runner and repositories share application and domain code, with separate execution credentials. Import and daily reporting work with no model and no remote job host. D-041 governs stack candidates. Adding an optional component requires hardware, license and recovery evidence.

```mermaid
flowchart LR
    Owner[Owner] --> Web[Private browser on laptop]
    Web --> API[Local API and session policy]
    Scheduler[Local task scheduler] --> Runner[Durable runner]
    API --> App[Application use cases]
    Runner --> App
    App --> Rules[Domain and action policies]
    App --> Ports[Repository and adapter interfaces]
    Ports --> DB[(PostgreSQL primary)]
    Ports --> Local[Granted files and local secret references]
    Ports --> Providers[Permitted read and delivery adapters]
    Public[Later public portfolio] --> Snapshot[Separately approved public content]
```

- Bind private HTTP and PostgreSQL listeners to `127.0.0.1` only. Enforce the exact Host and Origin rules in [security](../technical/SECURITY.md#local-network-and-key-custody). Startup verifies schema compatibility, writable storage and required secrets. When identity, policy or the database is unavailable, fail closed for private reads and mutations. Local recovery remains available to the operator. A missing optional provider only degrades its workflow.
- A browser renders authorised projections from the API. Domain services own rules and use repositories. An adapter can call an external provider only for a declared purpose and allowed endpoint. Authenticated APIs, background jobs and model tools use the same use cases and action policy. [Architecture boundaries](ARCHITECTURE.md)
- The later PWA can cache public static app assets. Private responses use no-store and never enter the offline cache. [Later web passkeys and linked-phone access](../technical/SECURITY.md#later-web-and-phone-authentication) require an approved network design with one stable private HTTPS hostname, exact origin and device checks, owner-device verification and a bounded defensive assessment. The public portfolio runs independently with a separate deployment, data store and secrets.
- D-042 allows GitHub for code storage and Actions checks. CI receives code and synthetic fixtures only. It runs reviewed tests and defensive checks with minimum token access and pinned dependencies or actions. Run the same checks locally before commit. Keep the local path usable if the free allowance stops CI. [D-042](DECISIONS.md) · [GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use)

### Listener and routing map

| Process or interface | Address | Callers and scope |
|---|---|---|
| FastAPI and the later same-origin browser client | Proposed `https://127.0.0.1:8443` | The browser or local client uses this origin. FastAPI routes `/v1` requests through session, role and resource checks. Verify the bind and trusted local certificate in Phase 1. |
| PostgreSQL | `127.0.0.1:5432` | The API and runner connect with separate restricted database roles. The browser has no database connection. |
| Windows Task Scheduler and local runner | No inbound TCP listener | Task Scheduler invokes the runner as a local process. The runner claims due jobs through PostgreSQL. |
| Redis if the Phase 4 broker qualifies | Proposed `6379/tcp` on the private WSL or container network | Celery and its approved dispatch processes use this listener. Publish no Windows host port. PostgreSQL remains the authority for jobs. |
| External APIs and owner email | Outbound only to configured provider destinations | Provider adapters enforce the approved endpoint and purpose. The separate public portfolio has its own origin and no route to the private app. |

For a daily report, sign in with `POST /v1/auth/login` and complete the second factor with `POST /v1/auth/verify`. Stage an import with `POST /v1/imports` and confirm its reviewed revision with `POST /v1/imports/{id}/confirm`. A manual run uses `POST /v1/runs`. Read progress and the published result with `GET /v1/jobs/{id}` and `GET /v1/reports/{id}`. The runner reaches these records through scoped repositories and starts no HTTP listener. Apply input validation, ownership, policy and effect approval at their respective points in this flow. See the [route catalogue](../technical/API_CONTRACTS.md).

## Module responsibilities and contracts

| Owner | Inputs and use cases | Published output or effect boundary |
|---|---|---|
| Identity and access | Provision local owner, authenticate, verify second factor, issue and revoke sessions, resolve workspace membership | Actor and authorised workspace bound to every use case. A URL resource ID conveys no authority. |
| Imports and evidence | Register a purpose and adapter, stage bytes or validated row data, parse, preview, correct, confirm | Versioned batch and confirmed rows attributed to their domain. Store source, event date, availability, import time and rights metadata. |
| Investments and market data | Resolve NSE/BSE identities, import prices and owner-confirmed fills, apply corporate actions, derive lots and sector/shared exposures, evaluate entry, recovery and no-loss exits | Dated report and immutable Buy, Add, Hold, Reduce, Sell or Wait revision. Owner records trades after executing them independently. |
| IPO | Verify issue and revisions, lot, window, segment, liquidity and risks | Evidence-linked assessment limited to one recommended lot per issue. Hand off confirmed blocks and settlements through Finance Commitments. The owner applies. |
| Expenses | Reconcile bank, card, UPI and cash facts, categories and matched transfers/refunds, reserves and obligations | Versioned cash summary with value, date, expiry, status and opaque inclusion references. Raw statement details stay inside Expenses. |
| Finance Commitments | Combine cash summary and owner-verified pending and completed cash events. Reconcile fills, bank inclusion and IPO blocks. | Allocation input with one version, counted effects and available cash. Canonical-stock headroom and current portfolio state are checked by Investments at publication. |
| Movies and series | Discover and verify work, match local filenames or pasted lists, collect owner actions, rank by taste | Versioned shortlist with Moctale link, optional runtime and artwork. Keep saves one pick on owner attestation. Derived taste stays service-only. |
| Cinema and music | Compare showtimes, venue and total-cost components. Read permitted recording sources and feedback. | Cinema comparison and independent title/venue preferences. Music suggestions and tightly scoped playlist proposals. |
| Shopping and technology | Curate relevant evidence, compare alternatives, evaluate sources and price completeness | Saved findings and decision history. Anything that changes the project goes through development and release review. |
| Career | Curate openings, compare an approved profile revision, suggest preparation and track outcomes | Scoped application tracker and exact submission proposal. Recruiter evidence is distinguishable from inferred or unknown outcomes. |
| Orchestration and memory | Reconstruct an authorised thread, select deterministic workflow, use evaluated optional models | Provenance-linked candidate explanations, resumable state and scoped preferences. Actions enter the policy service. |
| Policy, delivery and audit | Check grants and approvals, record attempts, deduplicate delivery and reconcile confirmed effects | In-app status and privacy-filtered owner email. Audit intent, authorisation, execution and reconciliation separately. |
| Public portfolio | Review exact copy, project facts, contact settings and licensed assets | Publish an approved artifact with its own rollback. The private app provides no live read path or session. |

Cross-domain calls carry actor scope, typed input, source revision and correlation ID. Read the smallest published projection. A correction supersedes its earlier version and marks dependent current outputs stale. Domain services access only their own tables and explicit read interfaces. The shared audit stream stores scoped outcome metadata and opaque record references. Use the [nine purpose-specific integration contracts](../technical/API_CONTRACTS.md#permitted-cross-module-projections). Global search authorises each domain before aggregation, including suggestions and counts. Search, cache and index results cannot extend the originating grant.

## Import to decision to delivery

1. An authorised owner stages a file, enters or corrects facts, or grants a folder through a laptop-side selection. The server restricts types and sizes. Parse in a bounded process with no ambient access. Persist a preview version and fingerprint. A failed or ambiguous unit stays in review. Never ask for bank login credentials or retain a statement-file password.
2. Confirm the matching preview revision. Commit canonical facts, their receipt and follow-up job together. A replay returns the committed receipt. Owner-confirmed positions, fills and cash effects remain the record even if they exceed the limits for recommendations.
3. The scheduled runner claims an eligible job and freezes the relevant source, domain and policy revisions. It calculates a domain result with provenance and checks those revisions at publication. A changed input produces a superseded result or a fresh job. Only a current eligible report can create a delivery intent.
4. Persist the report or decision and each intended notification in the same transaction. Retry local reads and calculations with bounded timeouts and capped exponential backoff with jitter. For external effects, distinguish a known failure from an unknown response. An uncertain completion goes to reconciliation.
5. Display status, as-of time, coverage, next expected run and reasons for withholding. A verified correction creates a new revision and preserves decision history. Use market session dates and source-availability times for finance, with UTC instants and explicit local display zones.

## Scheduling and recovery

```mermaid
stateDiagram-v2
    [*] --> Queued
    Queued --> Running: claim and lease
    Running --> Done: result and outbox committed
    Running --> RetryWait: retryable failure or lease expired
    RetryWait --> Running: due retry claimed with new lease
    Running --> Failed: terminal failure
    Running --> Superseded: input revision changed
    Queued --> Cancelled: disabled or deleted
    RetryWait --> Cancelled: disabled or deleted
    Running --> Cancelled: scope revoked before publication
```

- Use a unique schedule occurrence key per workspace, job kind, scope, logical period and explicit refresh generation. A refresh can only advance under a lock when an evidence or policy revision has changed. Scheduled daily reports use the eligible exchange session. User refreshes can reference a new input revision. Retries reuse the job ID and increment the attempt.
- Use the [scheduler-only policies and column grants](../technical/DATABASE_DESIGN.md#scheduler-access-under-forced-rls). In a short claim transaction, choose due work and increment its lease token. Persist the initiating actor and capability revision, or a purpose-scoped service actor for a scheduled job. Recheck membership and live capability at claim and final commit. The lease is checked against `clock_timestamp()` at the guarded write. The lease, actor authority, current input and privacy revisions guard result and outbox writes together. A late worker cannot publish. Apply row locking with `SKIP LOCKED` to queue claims. [PostgreSQL SELECT locking](https://www.postgresql.org/docs/17/sql-select.html)
- Stop claiming when draining. On waking or startup, recover expired jobs and catch up the latest eligible monitoring period, marking historical missed periods. Preserve distinct outstanding outcome checkpoints and approved replay work. Coalesce stale notifications into a clearly dated summary. Skip work whose source, grant or approval has expired.
- Database job state remains canonical during Phase 4 Redis and Celery qualification. Publish broker messages from durable dispatch records and reconcile undelivered records. Workers accept only job references, check the current lease and scope, and acknowledge after durable handling. Late acknowledgements permit redelivery. Business intent keys and external reconciliation protect effects on replay.

### Initial operating limits

Run at most one job at a time. Claim for 60 seconds using database time and renew every 20 seconds. Recovery scans at startup, resume and each minute while active. An expired lease cannot be renewed or publish. Use a five-second database lock timeout. Retry only a complete retry-safe operation, with a maximum of three attempts across all layers. For permitted reads use two seconds to connect, five seconds per attempt, random delay from zero to one then two seconds and a 20-second overall deadline. Respect provider delays by deferring the job. After five consecutive transient failures for one source, pause it for 15 minutes, then allow one probe. Validation, denied rights and unknown external effects take separate paths. Surface the failed state and next safe recovery action. These are pilot limits to verify in the [laptop trial](../planning/EVALUATION.md#laptop-trial).

A single daily summary includes current eligible updates. Urgent candidates include a verified invalidation of an active thesis, an imminent confirmed deadline, a material renewal change or a revoked capability. Use an immutable trigger ID, subject revision and channel to suppress repeats. A new eligible release or soundtrack may appear in the digest only with its domain grant. Never send a stale action after a missed run. Alert escalation for real use remains subject to the owner's policy.

## Action and model boundaries

| Risk | Required control and resulting state |
|---|---|
| Changing URL, hidden field, thread ID, worker job payload or saved destination | Resolve identity and workspace from a validated server session or verified dispatch. Reauthorise referenced target under the same owner and permissions. Enforce DB privileges and RLS. Return an opaque missing result for out-of-scope records. |
| Prompt injection or model overreach | Parse inputs and outputs against strict schemas. Treat URLs, imported text, filenames and model outputs as data. Give models scoped read views and the ability to propose an allowlisted tool action. The policy service decides and executes. Use no arbitrary code tool in the baseline. |
| External action | Store immutable type, exact payload hash, destination, grant revision, rule revision, approver, time and expiry. Require provider eligibility under D-042 separately from approval. Recheck ownership, permissions, versions, expiry and kill-switch generation at dispatch. Email to others, purchases, application submissions and source deletes require exact human approval. Trades and IPO applications have no execution adapter. |
| Approved action revoked or killed | The short dispatch gate serialises granting an attempt permit with the kill-switch state and grant revision. Stopping prevents new permits and cancels queued effects. Attempts already released to an adapter may be in flight and are shown as settling or unknown. Resume requires a new permit under current scope. |
| Adapter return lost | Persist stable effect ID and attempt before the call. If receipt or provider idempotency can prove the outcome, reconcile it. Otherwise show Unknown for human resolution and block automatic resend. |
| Owner email | Verified owner destination only for automatic alerts. At dispatch recheck report and source revisions, evidence expiry, current finance and permission generations, recipient verification, suppression and settings. Supersede obsolete alerts and recompute. Use the allowed template fields, priority, optional quiet hours and dedupe. The current rule allows stock symbol, suggested action and public price range. Omit balances, quantities, holdings value and P/L. |
| Model unavailable or quota spent | Use a deterministic path. The Phase 5 local model gateway enforces ₹0 paid spend and atomically reserves per-owner budget before dispatch, including retries and fallbacks. Track actual usage and release unused reservation. Cache approved inputs by scope, model, prompt and source version. |
| Local media or sensitive file | Use a short-lived, one-use picker handle bound to the verified local session and selected root identity. Verify containment and skip reparse points. Recheck grant at scan and publication. The baseline media grant permits name enumeration only. A later source-delete feature requires a separate capability and approval for a stable file identity, with containment and identity rechecked at execution. Keep deletion unavailable if these checks cannot be enforced on the object being deleted. |
| Data deletion during active work | Under one authoritative scope revision, deny access to affected data and advance its privacy generation. Search, cache, export download, job publication and effect dispatch check the current generation and subject eligibility. Pause the affected workspace if projections cannot be scoped reliably until cleanup completes. Previously released external effects retain their reconciliation state. |

Use OS-backed secret storage and separate credentials by runtime purpose. Audit grants, changes, action decisions and reconciliation with actor, target reference, outcome and correlation ID. Preserve private values outside standard logs. Phase 5 compares bounded retrieval with pgvector and tests LangGraph checkpoints, local models, the gateway and redacted traces. Remain on deterministic rules when the gates fail. Store product memory independently of source code tooling and enforce deletion and isolation on all retrieval paths. [Memory](../technical/MEMORY.md)

## Operations and scaling

| Concern | Baseline | Condition and response |
|---|---|---|
| Observability | Structured local events, run timing, schedule lag, retry and unknown counts, freshness, storage and recovery status | Add OpenTelemetry traces and local dashboards when data helps diagnose recurring failures. Extend to model/tool usage and evaluated prompts when those exist. Trace IDs carry no owner secrets or raw private content. |
| Availability and CAP | One authoritative primary. Source loss leaves explicitly dated read-only reports where permitted. DB loss blocks decisions and writes. No production run while the laptop is off. | A second owner-controlled host needs a demonstrated uptime objective and recovery drill. A read-only PostgreSQL replica may serve public and shared catalogue data only. Private reads, including historical reports, use the primary because scope binding requires a transaction write. Financial, ownership and approval writes require authoritative consistency. |
| Latency and load | Index scoped queries, bound upload, response and job concurrency, apply rate limits and backpressure | Capture latency, queue lag, memory, disk and query plans on the target laptop with synthetic representative data. Add a worker or owner/version-scoped cache after evidence of a bottleneck. |
| Distribution | One deployable modular application, internal typed interfaces and a transactional outbox | Use the [Phase 5 pub/sub and Kafka triggers](../technical/SYSTEM_STACK.md#how-the-parts-connect). Use a load balancer when replicas and health checks are justified. Partition large time series when plans or retention justify it. Shard or split services only after documenting correctness and recovery costs. |
| Public assets | Separate approved public artifact | A CDN or caching proxy is eligible only for public assets and an approved zero-cost deployment. Verify SEO, accessibility, forms, privacy and legal checklist against the chosen surface. |
| Backups and upgrades | Version schema, DB snapshot, local object manifest and recovery runbook. Recover into a quarantined instance before tasks resume. | Follow the [deletion and restore protocol](../technical/SECURITY.md#deletion-and-restore). Confirm proposed retention and recovery objectives in D-012. Test the exact candidate migration and rollback/recovery using synthetic data. Perform a restore drill before real private imports. [Database design](../technical/DATABASE_DESIGN.md) |

Use the [evaluation protocol](../planning/EVALUATION.md) and [security design](../technical/SECURITY.md) for numeric pilot limits, controls and stop conditions. Record actual measurements and unverified rollouts in the [acceptance record](../planning/DESIGN_ACCEPTANCE.md).
