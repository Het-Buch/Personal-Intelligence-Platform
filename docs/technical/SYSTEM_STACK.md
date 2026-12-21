# Full system stack

**Engineering baseline · 16 December 2026 · [D-041 to D-046](../architecture/DECISIONS.md)**

[PRD](../product/PRD.md) · [Architecture](../architecture/ARCHITECTURE.md) · [Technical requirements](TECHNICAL_REQUIREMENTS.md) · [Memory](MEMORY.md) · [Implementation plan](../planning/IMPLEMENTATION_PLAN.md)

Nothing from the owner's notes is dropped. Each capability has a delivery phase or a specific trigger. D-042 governs the eligible implementation of each capability. Use the decisions below for the next design handoff. The layer inventory preserves later candidates and their adoption triggers. A named candidate is never an automatic dependency. Business acceptance, installation, and executed release evidence are tracked separately in [design acceptance](../planning/DESIGN_ACCEPTANCE.md).

Every adopted component must meet [D-042](../architecture/DECISIONS.md). Its allowed exceptions cover Windows, GitHub for code and Actions, the owner's email for alerts, and permission-checked free data sources. The owner's free Figma Education plan supports design work with synthetic examples and approved public content. Use the [tool audit](TOOLING.md#supplied-repository-decisions) to verify the exact edition, license, version and dependencies before adoption.

## How the parts connect

The map covers all product phases. P means phase. Arrows show allowed data paths. The API and workers use the same application policies. Private data cannot flow to public hosting.

```mermaid
flowchart TB
    UI["P5 first screen · P7 private PWA"] --> API["P1 loopback API · login · scope"]
    OS["P1 Windows scheduler"] --> Q["P1 PostgreSQL jobs and leases"]
    API --> APP["P1 application rules · evidence · permissions"]
    APP --> Q
    Q --> RUN["P1 local runner"]
    RUN --> APP
    APP --> DB[("P1 PostgreSQL · RLS · audit")]
    DB --> BACK["P1 encrypted backup and recovery"]
    APP --> FILE["P1 permitted imports · local secrets"]
    APP --> STOCK["P2 Indian EOD report · P4 stocks and IPOs"]
    APP --> MONEY["P3 expenses and safe cash"]
    APP --> MEDIA["P5 movies · cinema · music"]
    APP --> FIND["P6 shopping · technology · career"]
    APP --> OUT["P1 outbox · P2 owner alerts · P7 inbox UI"]
    Q --> BROKER["P4 WSL · Engine and Compose · Redis · Celery and Beat"]
    BROKER --> RUN
    APP --> CACHE["P4 scoped cache"]
    OUT --> EVENTS["P5 Redis Pub/Sub · live screen updates · replay from outbox"]
    EVENTS --> API
    APP --> MEMORY["P5 threads · LangGraph PostgreSQL checkpointer and Store · pgvector"]
    MEMORY --> GATE["P5 local gateway · usage · zero paid spend"]
    GATE --> MODEL["P5 approved local models or rules"]
    MODEL --> POLICY["P5 validated proposals · human approval · kill switch"]
    POLICY --> OUT
    APP --> OBS["P1 logs and CI · P4 traces · P5 evals · P7 operational checks"]
    APP --> COPY["P8 explicitly approved public copy only"]
    COPY --> SITE["P8 isolated portfolio"]
```

The [runtime design](../architecture/SYSTEM_DESIGN.md#deployable-baseline) defines the starting deployment. PostgreSQL remains authoritative across the phases. Phase 0 sets the contracts and acceptance checks. A failed qualification leaves the capability on its safe local path with the failure recorded.

| Phase and trigger | Delivery and proof required | Fallback if blocked |
|---|---|---|
| 4, before parallel market replay and IPO processing | Qualify Linux packaging in WSL, Redis, Celery and Celery Beat. Simulate worker loss before and after commit, broker restart and duplicate messages. Confirm one logical outcome and bounded attempts. Celery Beat becomes the only schedule producer after qualification. Disable Windows schedule production before switching. Beat requests due work through the durable PostgreSQL scheduler and occurrence keys. | Keep Windows scheduler and durable local claims. Record WSL availability and memory as blockers. |
| 4, when the report and allocation services reuse the same dated query | Cache only derived reads. Key on owner, workspace, purpose, source, policy and privacy revisions. Compare cold and warm reads, then correct a source and revoke a grant. Both old keys must miss. | Query indexed PostgreSQL projections. No cached authorisation or cash decision. |
| 5, when inbox and recommendation refresh consume the same events | Publish refresh signals to Redis Pub/Sub channels. The API relays only scoped change notifications to authenticated screens over same-origin Server-Sent Events. Screens fetch current state through the API. Reconnect after a dropped message, recover from the outbox or refetch current state, deduplicate by event and consumer, and reject stale scopes. Redis delivers messages at most once. [Redis delivery semantics](https://redis.io/docs/latest/develop/pubsub/#delivery-semantics) | Poll the API and replay the outbox. |
| 5, first resumable entertainment workflow and semantic retrieval trial | Exercise LangGraph with a PostgreSQL checkpointer per scoped thread and a PostgreSQL Store for approved cross-thread preferences. Interrupt at approval, resume once, revoke and purge. Benchmark pgvector against scoped text search on the same held-out queries. | Use persisted domain state and text search. Keep embeddings disabled if quality, erasure or memory fails. |
| 5, before any model invocation | Route through one local gateway policy. Qualify LiteLLM open components and a local model runtime. Deny paid and remote routes, including retries and fallback. Enforce **₹0 paid spend** plus token, time and concurrency budgets in the application. Test a quota race and a model outage. | No model calls. Retain deterministic product paths. |

## Selected foundation and alternatives

| Boundary | Selected design | Reason and condition for change |
|---|---|---|
| Process | One deployment, one local Uvicorn API process and one separately invoked, single-job runner using the same domain services | A process exit must leave work recoverable from PostgreSQL. Profile failed latency or queue targets before adding processes. A broker introduces another failure boundary and Celery lacks native Windows support. |
| Language | Target a supported, patched standard CPython 3.14 x64 build in project `venv/` for the application. Existing 3.13.12 remains the documentation environment. | [Python release status](https://devguide.python.org/versions/) lists 3.13 in security-only maintenance. Choose a version receiving routine Windows binaries. Prove 3.14 wheel, driver and test compatibility first. A conflict requires recorded review before changing the runtime. |
| API | FastAPI, Uvicorn, strict Pydantic v2 request and response schemas. One synchronous request transaction at a time per session. | The API owns authorisation and presentation. Explicit output types limit accidental disclosure. Keep expensive parsing and ranking outside request threads. [FastAPI](https://fastapi.tiangolo.com/tutorial/response-model/) · [Strict validation](https://docs.pydantic.dev/latest/concepts/strict_mode/) |
| Storage | PostgreSQL 17, supported patched minor. SQLAlchemy 2 synchronous sessions over Psycopg 3 and reviewed Alembic migrations. | One session per unit of work. Use PostgreSQL in integration tests because RLS and concurrent claims are essential. Inspect every generated migration for constraints, grants and policies. [Version policy](https://www.postgresql.org/support/versioning/) · [Driver](https://www.psycopg.org/psycopg3/docs/basic/install.html) · [Migration limits](https://alembic.sqlalchemy.org/en/latest/autogenerate.html) |
| Rules and jobs | Deterministic Python, exact decimal arithmetic, bounded standard-library CSV parsing, PostgreSQL jobs and outbox, Windows Task Scheduler | Keeps imports, reports and outcomes useful without a model, cloud job or queue service. Use the [runner contract](../architecture/SYSTEM_DESIGN.md#scheduling-and-recovery). |
| Initial verification | pytest, Hypothesis, ephemeral real PostgreSQL with separate roles, generated OpenAPI contract tests, local structured metrics and redacted audit events | Use [phase-specific testing](../planning/TESTING.md#test-types-by-starting-phase) and qualify the [testing tool releases](TOOLING.md#testing-tool-eligibility) under D-042. Exercise graph review on the first application diff. |
| Private browser | Phase 5 React and TypeScript with a statically exported Next.js app shell served from the private origin. No private build-time data, external fonts or Node server in normal use. | Load data only through authenticated API calls. Prefer a single same-origin deployment. Validate refresh, deep links and offline safety. Disable telemetry and verify egress. [Static export](https://nextjs.org/docs/app/guides/static-exports) · [Telemetry](https://nextjs.org/telemetry) |
| Learning and search | Structured local facts and PostgreSQL text search first. Phase 5 adds checkpoint, retrieval and gateway qualification. | Use [measured promotion gates](../planning/EVALUATION.md#optional-model-and-retrieval-gate). Verify interruption, deletion and cross-owner isolation before enabling any new state store. |

The phase map assigns work. Adoption requires documented licence, cost, privacy, load and recovery checks. A missed gate keeps the local fallback active and creates a visible follow-up task.

## Stack by layer

| Layer | Technology | Job | Phase |
|---|---|---|---|
| App | Next.js, React, TypeScript, installable PWA | One app for laptop, Android and iOS | 5 first screen, 7 complete |
| Look and feel | Tailwind CSS, shadcn/ui, Lucide icons, Motion | Splash screen, loaders, light animations, icons, light and dark themes | 5, 7 |
| Data on screen | TanStack Query and Table, React Hook Form, Zod | Fast lists, forms with clear errors | 5, 7 |
| Charts | TradingView Lightweight Charts, Apache ECharts | Price charts, and simple portfolio and spending charts | 5, 7 |
| API | CPython 3.14 target, FastAPI, Uvicorn, Pydantic v2 | Versioned `/v1` API with strict schemas | 1 |
| Database | PostgreSQL 17, SQLAlchemy 2, Psycopg 3, Alembic | One source of truth, migrations, transactions, indexes | 1 |
| Jobs, first stage | PostgreSQL job table, Windows Task Scheduler | Daily runs with Queued, Running and Done states | 1 |
| Broker and workers | Redis, Celery and Celery Beat as the single schedule producer | Bounded concurrency, late acknowledgement and crash recovery against durable PostgreSQL state | 4 |
| Reliability | Bounded retries with Tenacity for adapters, short timeouts, exponential backoff with jitter, idempotency keys, circuit breaker, failed-job queue | One local business commit per intent. Reconcile unknown external outcomes before a resend. | 1 for core controls, 2 for Tenacity at the first retryable adapter |
| Memory | Owner-scoped PostgreSQL threads and preferences, LangGraph PostgreSQL checkpointer and Store, pgvector | Resume and verify scoped workflows. Compare retrieval against the text baseline. | 5 |
| AI models | Eligible local models, Ollama and LiteLLM open components | Small and larger model routing, permitted input caching, per-owner usage accounting and a hard ₹0 paid limit. Fail closed to rules. | 5 |
| Stock maths | Exact decimals first. Evaluate NumPy, pandas, SciPy and TA-Lib per feature | RSI, MACD, ranges and returns | 2 |
| Stock testing | backtesting.py or backtrader, chosen in phase 4, and PyPortfolioOpt | Backtests, and comparing how money is spread | 4 |
| Statements | pdfplumber, openpyxl, CSV | Read bank, card and UPI files | 3 |
| Alerts | Email to the owner, then in-app alerts | Daily summary and urgent alerts | 2, 7 |
| AI quality | OpenTelemetry traces and promptfoo, then self-hosted Langfuse | Trace every AI call, repeat fixed checks on every change | 5, Langfuse when a machine has the memory |
| System health | Structured logs, OpenTelemetry, Prometheus, Grafana | See slow, late or failed work | 1 logs, 4 traces, 7 dashboards |
| Tests | pytest, Playwright, axe, k6 | Rules, real screens, accessibility, load | 1, 5, 7 |
| Properties and regression | pytest and Hypothesis, reviewed synthetic snapshots | Exercise state and money invariants and catch changes in the daily report, equity decision card and cash summary | 1 onward as the affected workflow lands |
| Data validation and contracts | Strict Pydantic API schemas, declared inbound-file schemas, generated OpenAPI tests and provider fixtures. Evaluate Pandera and Schemathesis. | Reject invalid records before staging, show reasons in preview, and catch API or provider drift | 1 |
| Ranking evaluation | Point-in-time champion/challenger, shadow mode and live interleaving | Compare stock and expense rules offline and in shadow, then gather single-owner feedback for movie, music and job rankings | 4 for finance, 5–6 for rankings |
| Packages | pip inside `venv/`, npm for the app | Exact pinned versions, so every install is the same | 1, 5 |
| Build checks | Git with pre-commit hooks, then GitHub Actions | The same tests, evals and security checks before each commit and after each push | 1 |
| Packaging | Native Windows first. Docker Engine and Compose in WSL for Phase 4 qualification | Test isolated API, worker and broker restart and resource use. No Docker Desktop. | 1, 4 |
| Hosting | The laptop | Jobs catch up when it wakes. Nothing runs while it is off | 1 |

**Local preflight, 16 December 2026.** The existing project environment reports Python 3.13.12 and pip 25.3 only. Its pip help exposes hash and binary checks but no upload-age switch. Node 24.19.0 and npm 9.8.1 were present. PostgreSQL 17 service was running and loopback accepted a readiness probe. The client reported 17.9. This does not establish the running server patch, project database, role configuration or schema. Check the server, [17.12 release notes](https://www.postgresql.org/docs/17/release-17-12.html) and current supported patch before use. No installation or upgrade is part of this design review.

**Phase 1 prerequisite.** The project `venv/` needs pip **26.1 or later** for `--uploaded-prior-to P7D`. [pip 26.3](https://pypi.org/project/pip/26.3/) passes the seven-day age rule on this review date. Verify provenance and hashes at bootstrap. See [the audit](TOOLING.md#additional-foundation-dependencies).

## Security

| Level | Control | How | Phase |
|---|---|---|---|
| 1 | Changing a URL never opens someone else's data | Ownership check in the API and PostgreSQL RLS, tested with two users | 1 |
| 1 | Login | Argon2id password hash, two-step login with an authenticator code, passkey later | 1, before private use |
| 1 | Secrets manager | Windows Credential Manager on the laptop | 1 |
| 2 | Release cooldown | Verify registry timestamps, including locked transitive artifacts. Wait 7 days before using a new package version, with [pip](https://pip.pypa.io/en/stable/cli/pip_install/) `--uploaded-prior-to P7D` and [npm](https://docs.npmjs.com/cli/v11/using-npm/config) `min-release-age=7` | 1 Python, 5 app |
| 2 | Approved build scripts | Ready-built Python packages only, with pip `--only-binary :all:`. Disable npm scripts by default. If essential, pin a verified npm supporting project `allowScripts` with `strict-allow-scripts` and test rejection of an unlisted package | 1 Python, 5 app |
| 2 | Secret blocking | gitleaks before each commit and push. GitHub push protection also helps while the repository is public | 1 |
| 2 | Python dependency and static checks | Use pip-audit with the pinned dependency set and evaluate Bandit. Run the qualified checks locally and in Actions, alongside secret scanning and permission/RLS tests. | 1 |
| 3 | Least-privilege tools | Each agent tool gets only the access it needs | 5 |
| 3 | Human approval | Eligible channel plus exact approval required for email to others, deletes, purchases and job applications. The owner places every trade | 2 |
| 3 | Audit logs and kill switch | Every action recorded, and one switch that stops new ones | 2 |
| AI | OWASP LLM Top 10 | Prompt injection tests, outside text treated as data, Pydantic checks on tool inputs, spending limits | 5 |
| AI | Code sandbox | A local container with no network | Only if the agent must run code |
| Scan | OWASP ZAP | Run the bounded scan against the isolated owned app with synthetic data before phone or network access and before each applicable release. | 7 |
| Scan | MobSF | Scan the Android package if the PWA is packaged as an app | 7 |
| Shield | Public ingress protection | No private WAF. Assess the exact self-hosted SafeLine distribution or an eligible alternative only for a public server. | Conditional, 8 |

The owner executes trades and IPO applications manually under D-003. Approval workflows govern other supported actions with external effects. Apply the [security and recovery design](SECURITY.md) across these layers.

## System design concepts

| Concept | Where it lives | State |
|---|---|---|
| APIs, authentication, rate limiting | FastAPI | Phase 1 |
| Transactions, idempotency, concurrency | PostgreSQL transactions, unique keys and job leases | Phase 1 |
| Indexing | Indexes matched to real queries | Phase 1 |
| Resilience, observability | Retries, timeouts, logs, traces and recovery tests | Phase 1 onward |
| Caching | Scoped summary cache with invalidation and cold-read comparison | Phase 4 |
| Pub/Sub | Redis channels for live screen refresh and inbox and ranking events, with outbox replay and cursor recovery | Phase 5 |
| CAP theorem | Money, permissions and approvals choose consistency. Price and movie views may show older data with its date | Design rule now |
| CDN | Static files of the public site | Phase 8 |
| Microservices | One application with strict module borders, so a module can move out later | Trigger: a module needs its own scaling or release |
| Scalability, load balancing | The API keeps no session in memory, so more copies can run | Trigger: one copy misses its speed target |
| Replication | A PostgreSQL read-only replica for public and shared catalogue reads. Private reads use the primary for scope binding. | Trigger: an approved deployment needs failover or more public read capacity |
| Sharding | Every private row carries its owner, which would be the shard key | Trigger: one database is too small |
| Kafka | Evaluate an event log if two independent consumers require ordered replay and the outbox cannot catch up in the two-minute recovery trial on three runs | Preserve database effect keys and consumer cursors across migration |

Reassess topology with measured workload, failure recovery, privacy and cost evidence. Distribution may require a data migration and a new consistency design.

## What limits the timing

- **Memory.** The laptop has 7.9 GB, and 0.9 GB was free when checked with normal apps open. Run heavy containers one at a time.
- **Redis and Celery need Linux containers here.** [Celery does not support Windows](https://docs.celeryq.dev/en/stable/faq.html#windows) and [Redis on Windows](https://redis.io/docs/latest/operate/oss_and_stack/install/archive/install-redis/install-redis-on-windows/) runs through WSL, Docker or a partner build. The phase 1 job table uses the same states and keys, so only the runner changes.
- **Langfuse stays deferred.** Its [self-hosted services](https://langfuse.com/self-hosting/configuration/scaling) must fit the measured budget of the target machine. Start with structured local events. Add OpenTelemetry when trace correlation is required.
- **pgvector on Windows** needs a [build with Visual Studio C++ tools](https://github.com/pgvector/pgvector) or a container.

## Keeping it at ₹0

| Item | Budget boundary reviewed 16 December 2026 | Fallback |
|---|---|---|
| [GitHub Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions) | Standard public-repository runners or verified included private allowance. Disable paid usage and larger runners. Check storage and actual account settings first. | Mandatory local checks, mark any required missing CI run as blocked |
| [GitHub push protection](https://docs.github.com/en/code-security/secret-scanning/introduction/about-push-protection) | Verify coverage for this account, repository and secret type. No paid add-on. | gitleaks on the laptop |
| SafeLine WAF | The [source repository](https://github.com/chaitin/SafeLine) lists GPL-3.0. Check the exact packaged components, hosting and service terms separately. | Keep public ingress disabled until its protection is verified |
| AI models | Local models with eligible licences for weights and required artifacts, chosen in [D-031](../architecture/DECISIONS.md) | Rule-based fallback |

The ₹0 paid-service ceiling holds even with local models enabled. The gateway must reject a paid route before dispatch. Check both attempted and actual usage after retries.

## How work gets built and checked

Plan, build, challenge, run, verify, then ship. The builder never grades its own work, and only executed checks count. See the [workflow](../planning/AGENT_WORKFLOW.md).

| Step | Tools |
|---|---|
| Plan | grill-me for open questions, find-skills for missing abilities |
| Design | Figma Education for app screens, web and portfolio design, FigJam for diagrams, local wireframes, and frontend-design |
| Build | Ponytail, project `venv/`, separate branches |
| Challenge | Independent reviewer, code-review-graph, and [Alibaba Open Code Review](https://github.com/alibaba/open-code-review) once it runs with a free local model |
| Run and verify | pytest, Playwright, agent-browser on our own app, k6, OWASP ZAP |

The [tool audit](TOOLING.md#supplied-repository-decisions) screens the original 104 entries. Additional runtime dependencies require the same review. Neither an upstream licence nor a free plan proves fitness on this laptop.

## Launch checklists

**Trust and legal, all 20.** Privacy policy · terms of service · refund policy · cookie policy · cookie consent banner · form consents · no unnecessary data · third-party SDK audit · no dark patterns · no hidden fees · no fake reviews · no unsupported claims · image alt text · colour contrast · keyboard navigation · business details · age consent where children's data is collected · unsubscribe link in emails · licensed fonts and images · data deletion request.

**Website, all 20.** Custom 404 · title per page · description per page · main action visible first · favicon set · robots.txt · sitemap.xml · Open Graph image · alt text on every image · mobile breakpoints · sticky mobile action · loading states · form error states · thank-you page · privacy page · terms page · cookie banner · analytics · real contact address · compressed images.

Accessibility, data minimisation, licensed assets, loading states and form errors apply to the private app in phases 5 and 7. The rest are release checks for the public site in phase 8. A refund policy, age consent or cookie banner is needed only if the site charges money, collects children's data or sets such cookies. Record that answer instead of skipping the item.
