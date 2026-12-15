# Full system stack

**Design draft · 14 December 2026 · Proposed in [D-041](../architecture/DECISIONS.md)**

[PRD](../product/PRD.md) · [Architecture](../architecture/ARCHITECTURE.md) · [Technical requirements](TECHNICAL_REQUIREMENTS.md) · [Memory](MEMORY.md) · [Implementation plan](../planning/IMPLEMENTATION_PLAN.md)

This is the single list of what the whole system uses, for every module. Each item has a job and a phase. Phases follow the [implementation plan](../planning/IMPLEMENTATION_PLAN.md). Nothing from the owner's notes is dropped. An item that cannot help one user on one laptop yet has a named trigger instead of a date.

Every tool is open source and free, as decided in [D-042](../architecture/DECISIONS.md). Where a named tool was closed, paid or barred from resale, an open tool does the same job, so no capability is dropped. The only closed parts are free things the owner already has: Windows, GitHub for storing the code and running tests and security checks in Actions, the owner's email account for alerts, and free data sources such as exchange price files. The [tool audit](TOOLING.md#supplied-repository-decisions) holds the license and cost check for every tool here.

## How the parts connect

```mermaid
flowchart TD
    UI[Next.js PWA on laptop and phone]
    API[FastAPI with login, ownership checks and rate limits]
    MOD[Modules: stocks, IPOs, expenses, movies, cinema, music, shopping, tech, career]
    Q[Redis broker and Celery workers]
    AG[LangGraph agent with approved tools only]
    GW[LiteLLM gateway with budgets]
    DB[(PostgreSQL 17 with RLS and pgvector)]
    EXT[Price files, Moctale links, job and tech sources]
    OBS[Logs, traces, audit and evals]
    UI --> API --> MOD --> DB
    API --> Q --> MOD
    MOD --> AG --> GW
    AG --> DB
    Q --> EXT
    API --> OBS
    Q --> OBS
    GW --> OBS
```

The UI never reaches the database directly. The agent reaches tools and data only through the modules and their permission checks.

## Stack by layer

| Layer | Technology | Job | Phase |
|---|---|---|---|
| App | Next.js, React, TypeScript, installable PWA | One app for laptop, Android and iOS | 5 first screen, 7 complete |
| Look and feel | Tailwind CSS, shadcn/ui, Lucide icons, Motion | Splash screen, loaders, light animations, icons, light and dark themes | 5, 7 |
| Data on screen | TanStack Query and Table, React Hook Form, Zod | Fast lists, forms with clear errors | 5, 7 |
| Charts | TradingView Lightweight Charts, Apache ECharts | Price charts, and simple portfolio and spending charts | 5, 7 |
| API | Python 3.13, FastAPI, Pydantic | Versioned `/v1` API with every input validated | 1 |
| Database | PostgreSQL 17, SQLAlchemy, Alembic | One source of truth, migrations, transactions, indexes | 1 |
| Jobs, first stage | PostgreSQL job table, Windows Task Scheduler | Daily runs with Queued, Running and Done states | 1 |
| Jobs, full stage | Redis broker, Celery workers, Celery Beat | Many jobs at once, `acks_late`, redelivery after a crash | 4 |
| Reliability | Tenacity, short timeouts, exponential backoff with jitter, idempotency keys, circuit breaker, failed-job queue | A repeated or crashed job never acts twice | 1 |
| Memory | LangGraph, Postgres checkpointer with a `thread_id` per conversation, Postgres store, pgvector embeddings | Resume conversations, remember preferences, search by meaning | 5 |
| AI models | Models with an OSI-approved license on their weights, run on the laptop through Ollama and routed by LiteLLM's open-source gateway | Small model for simple tasks, larger one for complex tasks, cached inputs, per-user budget, usage tracking, hard limits. Rules take over when no model fits | 5 |
| Stock maths | pandas, NumPy, SciPy, TA-Lib | RSI, MACD, ranges and returns | 2 |
| Stock testing | backtesting.py or backtrader, chosen in phase 4, and PyPortfolioOpt | Backtests, and comparing how money is spread | 4 |
| Statements | pdfplumber, openpyxl, CSV | Read bank, card and UPI files | 3 |
| Alerts | Email to the owner, then in-app alerts | Daily summary and urgent alerts | 2, 7 |
| AI quality | OpenTelemetry traces and promptfoo, then self-hosted Langfuse | Trace every AI call, repeat fixed checks on every change | 5, Langfuse when a machine has the memory |
| System health | Structured logs, OpenTelemetry, Prometheus, Grafana | See slow, late or failed work | 1 logs, 4 traces, 7 dashboards |
| Tests | pytest, Playwright, axe, k6 | Rules, real screens, accessibility, load | 1, 5, 7 |
| Packages | pip inside `venv/`, npm for the app | Exact pinned versions, so every install is the same | 1, 5 |
| Build checks | Git with pre-commit hooks, then GitHub Actions | The same tests, evals and security checks before each commit and after each push | 1 |
| Packaging | Docker Engine and Compose inside WSL | Same API, worker and Redis setup everywhere | 4 |
| Hosting | The laptop | Jobs catch up when it wakes. Nothing runs while it is off | 1 |

Python packages live in the project `venv/`. Check each package for Python 3.13 support before pinning it. The pip 25.3 and npm 9.8 installed on 14 December 2026 are too old for the release cooldown below, so update both first.

## Security

| Level | Control | How | Phase |
|---|---|---|---|
| 1 | Changing a URL never opens someone else's data | Ownership check in the API and PostgreSQL RLS, tested with two users | 1 |
| 1 | Login | Argon2 password hash, two-step login with an authenticator code, passkey later | 1, required before phone access |
| 1 | Secrets manager | Windows Credential Manager on the laptop | 1 |
| 2 | Release cooldown | Wait 7 days before using a new package version, with [pip](https://pip.pypa.io/en/stable/cli/pip_install/) `--uploaded-prior-to P7D` and [npm](https://docs.npmjs.com/cli/v11/using-npm/config) `min-release-age=7` | 1 Python, 5 app |
| 2 | Approved build scripts | Ready-built Python packages only, with pip `--only-binary :all:`. Only packages listed in npm `allowScripts` may run install scripts | 1 Python, 5 app |
| 2 | Secret blocking | gitleaks before each commit and push. GitHub push protection also helps while the repository is public | 1 |
| 3 | Least-privilege tools | Each agent tool gets only the access it needs | 5 |
| 3 | Human approval | Required for email to others, deletes, purchases and job applications. The owner places every trade | 2 |
| 3 | Audit logs and kill switch | Every action recorded, and one switch that stops new ones | 2 |
| AI | OWASP LLM Top 10 | Prompt injection tests, outside text treated as data, Pydantic checks on tool inputs, spending limits | 5 |
| AI | Code sandbox | A local container with no network | Only if the agent must run code |
| Scan | OWASP ZAP | Scan the running app before phone or network access and before each release | 7 |
| Scan | MobSF | Scan the Android package if the PWA is packaged as an app | 7 |
| Shield | SafeLine WAF | In front of any part that runs on our own Linux server | 8 |

"Manager approval" for money means the owner's own approval, as recorded in D-003.

## System design concepts

| Concept | Where it lives | State |
|---|---|---|
| APIs, authentication, rate limiting | FastAPI | Phase 1 |
| Transactions, idempotency, concurrency | PostgreSQL transactions, unique keys and job leases | Phase 1 |
| Indexing | Indexes matched to real queries | Phase 1 |
| Resilience, observability | Retries, timeouts, logs, traces and recovery tests | Phase 1 onward |
| Caching | PostgreSQL summaries first, Redis from phase 4. Stale prices never drive a decision | Phase 4 |
| Pub/Sub | Redis channels for live updates to the app | Phase 5 |
| CAP theorem | Money, permissions and approvals choose consistency. Price and movie views may show older data with its date | Design rule now |
| CDN | Static files of the public site | Phase 8 |
| Microservices | One application with strict module borders, so a module can move out later | Trigger: a module needs its own scaling or release |
| Scalability, load balancing | The API keeps no session in memory, so more copies can run | Trigger: one copy misses its speed target |
| Replication | A PostgreSQL read copy | Trigger: hosted use needs failover or heavy reads |
| Sharding | Every private row carries its owner, which would be the shard key | Trigger: one database is too small |
| Kafka | Replaces Redis where many services must replay the same events | Trigger: several independent consumers need replay |

Switching the last five on today would use memory and give one user nothing. The design keeps each one possible without a rewrite.

## What limits the timing

- **Memory.** The laptop has 7.9 GB, and 0.9 GB was free when checked with normal apps open. Run heavy containers one at a time.
- **Redis and Celery need Linux containers here.** [Celery does not support Windows](https://docs.celeryq.dev/en/stable/faq.html#windows) and [Redis on Windows](https://redis.io/docs/latest/operate/oss_and_stack/install/archive/install-redis/install-redis-on-windows/) runs through WSL, Docker or a partner build. The phase 1 job table uses the same states and keys, so only the runner changes.
- **Langfuse waits for a bigger machine.** [Self-hosting](https://langfuse.com/self-hosting/configuration/scaling) asks for more than 20 GB of memory across its parts, and its cloud service is not used. OpenTelemetry traces cover the job until then.
- **pgvector on Windows** needs a [build with Visual Studio C++ tools](https://github.com/pgvector/pgvector) or a container.

## Keeping it at ₹0

| Item | Free limit found on 14 December 2026 | When it runs out |
|---|---|---|
| [GitHub Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions) | Free on public repositories. Private runs stop at the included quota when no card is on file | Checks on the laptop |
| [GitHub push protection](https://github.blog/changelog/2025-03-04-introducing-github-secret-protection-and-github-code-security/) | Free on public repositories, paid on private ones | gitleaks on the laptop |
| SafeLine WAF | Personal edition is free, the server under it may not be | Use the site host's own protection |
| AI models | Open-weight models on the laptop, chosen in [D-031](../architecture/DECISIONS.md) | Rule-based fallback |

LiteLLM's hard limit is set to ₹0 until the owner approves a paid amount. Recheck every limit before relying on it.

## How work gets built and checked

Plan, build, challenge, run, verify, then ship. The builder never grades its own work, and only executed checks count. See the [workflow](../planning/AGENT_WORKFLOW.md).

| Step | Tools |
|---|---|
| Plan | grill-me for open questions, find-skills for missing abilities |
| Design | The local wireframe, frontend-design |
| Build | Ponytail, project `venv/`, separate branches |
| Challenge | Independent reviewer, code-review-graph, and [Alibaba Open Code Review](https://github.com/alibaba/open-code-review) once it runs with a free local model |
| Run and verify | pytest, Playwright, agent-browser on our own app, k6, OWASP ZAP |

The license and cost check for every tool, including all 40 researched repositories, is in the [tool audit](TOOLING.md#supplied-repository-decisions).

## Launch checklists

**Trust and legal, all 20.** Privacy policy · terms of service · refund policy · cookie policy · cookie consent banner · form consents · no unnecessary data · third-party SDK audit · no dark patterns · no hidden fees · no fake reviews · no unsupported claims · image alt text · colour contrast · keyboard navigation · business details · age consent where children's data is collected · unsubscribe link in emails · licensed fonts and images · data deletion request.

**Website, all 20.** Custom 404 · title per page · description per page · main action visible first · favicon set · robots.txt · sitemap.xml · Open Graph image · alt text on every image · mobile breakpoints · sticky mobile action · loading states · form error states · thank-you page · privacy page · terms page · cookie banner · analytics · real contact address · compressed images.

Accessibility, data minimisation, licensed assets, loading states and form errors apply to the private app in phases 5 and 7. The rest are release checks for the public site in phase 8. A refund policy, age consent or cookie banner is needed only if the site charges money, collects children's data or sets such cookies. Record that answer instead of skipping the item.
