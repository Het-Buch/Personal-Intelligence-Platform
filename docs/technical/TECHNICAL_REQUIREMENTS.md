# Technical requirements

**Design baseline · 14 December 2026**

[PRD](../product/PRD.md) · [Architecture](../architecture/ARCHITECTURE.md) · [Workflows](../design/FLOWS.md) · [Memory](MEMORY.md) · [Tooling](TOOLING.md)

## Local runtime and deployment

| Layer | Proposed baseline | Condition for expanding |
|---|---|---|
| API and logic | Python, FastAPI, validated request/adapter contracts, and deterministic finance calculations | Add services when measured throughput, isolation, or change ownership calls for it. |
| Persistence | Local PostgreSQL, migrations, separate schema ownership and application roles | Add partitioning, replicas, sharding or external storage when profiling or recovery needs justify them. |
| Scheduling | Windows scheduling or a local runner that reads and claims durable job records | Evaluate Redis/Celery when concurrency and restart tests justify a broker. Kafka and pub/sub need a concrete independent-consumer, replay, ordering or throughput requirement. |
| Local development | Project-local venv/ on Windows. A container environment remains optional for reproducibility. | Pin a supported Python version and dependencies once the first application slice is authorised. |
| Client | Private responsive web/PWA planned after requirements and system design. API workflows can be demonstrated locally before rich UI. | Choose frontend framework and mobile access based on actual sharing and device needs. Validate the HTTPS and device requirements before remote access. |
| Remote work | Optional free, limited public-data jobs. Keep private processing local by default. | A remote worker or host must have a measured purpose, approved data boundary, sustainable quota, and local fallback. |

The laptop follows its power state. On resume or startup, reconcile interrupted work and catch up without duplicate reports. If using Railway, its Free plan has limited resources and services can sleep or stop at the quota. Evaluate it for a bounded test rather than depending on guaranteed continuous operation. GitHub Actions can run verification within its included quota, with billing disabled or controlled. A scheduled cloud workflow can be delayed. [Railway Free plan](https://docs.railway.com/pricing/free-plan) · [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) · [GitHub scheduling](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

## Data and storage contracts

| Record families | Required fields and integrity |
|---|---|
| Identity and permission | User/workspace identity, role, scope, resource ownership and expiry. Foreign keys and write guards prevent cross-owner associations. |
| Import and evidence | Owner, source identifier, content fingerprint, parser version, data time, observed time, validation state and retained evidence reference. Staged data expires under the retention policy. |
| Market and holdings | Instrument/market identity, lots, signed transaction quantities, currency, applicable precision, cash and corporate-action events. Use decimal arithmetic. Preserve event and adjustment provenance. |
| Decisions, outcomes and alerts | Owner/domain, evidence refs, output state, rule version, freshness, trace/job ID, effect dedupe key, timestamp and successor link. Record observed outcomes separately. |
| Jobs and approved actions | Key, scope, state, attempt, lease, retry time, approval version, recipient, completion evidence, last error class and timestamps. Database uniqueness is scoped to the correct business operation. |
| Personal data and memory | Scoped threads, preferences and feedback. Corrections and deletion propagate to derived indexes. Domain ledgers are canonical. |

## API contracts to specify

Candidate routes use an authenticated owner context and versioned response schemas. The identity comes from the session. Say which operations return a current snapshot, which accept an idempotency key, and which create asynchronous work.

| Candidate route | Behaviour |
|---|---|
| POST /v1/imports | Validate source, stage input and return an import ID with validation state. Repeat submissions with the same key and matching content return the prior result. |
| POST /v1/imports/{id}/confirm | Check ownership, preview version, and duplicate/conflict decisions. Commit the records and durable refresh request atomically. |
| GET /v1/portfolio and GET /v1/watchlists | Return permitted data, currencies and source timestamps. Lists use bounded pagination. |
| POST /v1/runs and GET /v1/jobs/{id} | Create or resume a scoped run. Read attempts and error class, with safe user-facing messages. |
| GET /v1/decisions and GET /v1/decisions/{id} | Read current and historical decisions and permitted evidence. Return eligibility, reason, and freshness alongside results. |
| POST /v1/action-proposals/{id}/approval | Bind approval to the versioned action and record identity and time. Recheck independently at execution. |
| POST /v1/controls/stop | Persist the owner’s stop action. New side effects are blocked after policy evaluation, including queued actions. Record actions already in flight and their outcomes. |

Final route schemas, error codes, permission tables and rate limits are design acceptance items before an affected workflow is implemented.

## Jobs, consistency and performance

Use explicit states for queued, running, retryable, succeeded, failed and cancelled work. Use awaiting-approval where the workflow requires it. Claim in a transaction and use a scoped lease. A timed-out worker loses the lease and cannot publish a stale result. Make import and report effects idempotent through unique business keys and one transaction for result and delivery intent. Reconcile unknown external outcomes before retrying them. If Celery is chosen, verify broker acknowledgement, worker-loss behaviour, redelivery and retry caps through an interrupted-worker test. Late acknowledgement alone does not cover every worker loss. [Celery task configuration](https://docs.celeryq.dev/en/stable/userguide/configuration.html#task-reject-on-worker-lost)

Set timeouts per external adapter. Retry transient failures with capped exponential backoff and jitter. Surface deterministic validation errors immediately. Use small batches, rate limits, indexes matching access patterns and cache keys scoped by owner and freshness. Redis or a shared cache is optional. Caches carry invalidation rules and cannot decide access. Track read latency, schedule lag, queue age, errors, memory and database size on the reference laptop. Set numeric targets after measuring the baseline.

Map CAP and consistency to a real boundary. Access, permission changes, ledger writes and approval state require consistent authoritative reads and writes. A disconnected external source may leave dated read-only results available. Add load balancing, CDN delivery, replication, partitioning, sharding or microservices only with a measured bottleneck, recovery requirement or separate public-facing need.

## Security and verification

- Check resource and action permissions in the API, workers, downloads, and exports. Enable PostgreSQL RLS for private owner-scoped data. Give API and worker roles neither ownership nor bypass privileges and isolate the migration role. Test read, insert, update and delete policies with two synthetic owners. [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
- Use input schemas, approved file types/limits, restricted local folders, secrets outside source and client bundles, owner-scoped traces, encrypted backups, and least-privilege tool credentials. Remove identifiers and raw private contents from test fixtures and logs.
- Treat external content as data. Apply deterministic tool inputs and allowlists, documented approvals, revocation and kill-switch checks. Before enabling code execution, test a small-scope sandbox with restricted network and secrets. E2B is a candidate requiring a zero-cost and privacy check.
- Keep model routing, cost avoidance and prompt evaluations measurable. Automatic actions and deterministic calculations have a no-paid-model path. LiteLLM, Langfuse and promptfoo are candidates. Measure quality against fixed examples and record actual execution and privacy outcomes.
- Track authorisation, dedupe, arithmetic and rollback/recovery regressions in executed tests. Keep security scans bounded to the owned application and chosen environment. CI uses approved dependencies and free quotas. See [tooling](TOOLING.md) and [release stages](../planning/IMPLEMENTATION_PLAN.md).

## Provider acceptance

For market/IPO data, Moctale, Reddit, cinemas, music, shopping and jobs, document the official source and allowed access, covered data, refresh and rate limits, costs/quotas, freshness marker, retry rules and manual fallback. Provider licences and public-site availability must be checked before automation. Keep private data outside any source test and use verified static fixtures for repeatable test cases.
