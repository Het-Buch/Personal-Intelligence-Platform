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

## Equity feature engineering

Start with versioned calculations on validated, completed daily open, high, low, close and volume bars. Record the source, exchange, currency, session, availability time, price-adjustment basis and corporate actions. Compare indicators against a documented, consistently adjusted series. Use verified price data on the current share basis for entry and exit levels. Keep confirmed actual fill prices and quantities separate. Mark a missing session, mismatched instrument or currency, unresolved corporate action, or insufficient history explicitly. Withhold the affected feature or recommendation until its required inputs are valid.

| Feature | Proposed starting definition and purpose |
|---|---|
| Trend | Compare the close with 20- and 50-session simple moving averages. Use the prior 20 sessions' highs and lows as context for entry and exit ranges. |
| MACD | Use close-based 12- and 26-session exponential averages for the MACD line, a 9-session exponential average of the line for the signal, and their difference for the histogram. Show crossovers as evidence of changing momentum. [TA-Lib MACD definition](https://github.com/TA-Lib/ta-lib/blob/main/src/ta_func/ta_MACD.c) |
| RSI | Use Wilder's 14-session calculation. Show the reading and direction of change as momentum context. Treat a flat window as uninformative. [TA-Lib RSI definition](https://github.com/TA-Lib/ta-lib/blob/main/src/ta_func/ta_RSI.c) |
| Volatility | Use 14-session average true range and its ratio to price to assess price swings and range width. |
| Volume and liquidity | Compare the latest session volume with the median of the previous 20 sessions. Use reported turnover, or explicitly labelled close times volume as a turnover proxy, to flag thin trading. |
| Relative and portfolio context | Compare 20-session returns with an appropriate benchmark on a consistent basis. Check current position and sector exposure against the owner's approved limits before proposing size. |

Pin parameters, warm-up and formula conventions at implementation and verify against independent reference values. Persist feature and rule versions, timestamps and reasons with each decision. Treat correlated signals as related evidence. Derive candidate entry and target ranges from price structure and volatility. Select and validate holding and exit rules with historical scenarios, downside, liquidity and costs. Before evaluating later data, define the minimum sample, acceptable drawdown and net results needed to use a rule. Compare with a simpler rule and the benchmark. If the evidence cannot support a range or window, display an explanation and wait. Keep exact recorded prices for calculations. Define action ranges with exchange-valid boundaries and use whole currency units where the rule supports them. Display those same boundaries at the precision needed to preserve eligibility. Additional indicators require a distinct purpose and evidence of value.

## Local media collection

The owner-scoped local service accepts an explicit folder grant chosen on the laptop. Store the root locally and support revocation. Enumerate only names and entry types of supported media files within the granted directory tree. Verify containment and skip symbolic links, junctions, other reparse points and known partial download names. Leave file contents, tags and media streams unread. Keep raw filenames and full paths local and out of standard logs. If a permitted provider is used for matching, send only the minimum cleaned title, year or work type needed. Treat pasted strings and filenames as untrusted text. Reuse the versioned import preview and the durable local runner. Recheck the grant before scanning and before publishing discovery results. If revoked during a run, stop discovery and discard uncommitted results. Unavailable sources leave curated records intact. A revoked source requires a new grant.

Keep source entries separate from the confirmed title identity so multiple encodes, episodes, or a pasted list can resolve to one collection entry. Match using title, year, work type and supporting evidence where needed. Preserve owner corrections across rescans. Deduplicate by owner and confirmed title identity, including remakes and distinct series. Retain separate episode identifiers where recognised. Never use a filename as proof of watch status, official metadata or Moctale eligibility. Gracefully resume after downtime and preserve confirmations and feedback if files are renamed, removed or unavailable.

Support one title per line with optional release year in parentheses. For lists with existing feedback, define a pasteable CSV with columns `title,year,kind,watch_status,reaction,rating,comment`. Only title is required. Use `movie` or `show` for kind, `unknown`, `watched` or `not_watched` for watch status, and `loved`, `liked` or `didnt_like` for reaction. Blank year and kind are resolved at preview. Missing feedback fields preserve existing values. Surface conflicting combinations, such as `not_watched` with a reaction, for correction. Validate the proposed pilot score scale of whole numbers from 0 through 10, preserve comments as text, and preview imported feedback along with title matches. A rating without watched status requires confirmation before it can become post-watch feedback. Replayed imports leave ratings unchanged. Require an explicit choice before a conflicting imported value replaces existing feedback. This allows a list or ratings prepared in chat to be imported later through the same review workflow.

```csv
title,year,kind,watch_status,reaction,rating,comment
Paper Skies,2024,movie,watched,liked,8,"I liked the quieter pacing."
The Lantern Room,2022,show,not_watched,,,
```

## Movie recommendation evidence

- Resolve identity using title or alternate title, original release year and work type. Use director or original language to resolve remakes and same-name titles. Store the direct Moctale title URL, both verified percentages and the verification time. Conflicting signals, such as a visible percentage alongside "No Reviews Yet" require confirmation through an authorised view or other evidence from Moctale before the gate can pass. A search snippet, another review site's score or a guessed URL cannot clear the gate. [Example Moctale title page](https://www.moctale.in/content/96-2018)
- Verify the release year and the official runtime against the studio, distributor, authorised streaming service or an official classification record such as [India's CBFC](https://www.cbfcindia.gov.in/search-film.php) or the BBFC. Prefer the record for the actual edition and territory being recommended. Keep the original release year separate from dates for re-releases and alternate cuts. For runtime, record the version, source URL, verification time and precision published by the source. Preserve an approximate label where applicable. In a runtime conflict, resolve the edition or withhold the card. For shows, label official episode duration at episode or season scope where available. [BBFC edition-specific example](https://www.bbfc.co.uk/release/blade-runner-final-cut-q29sbgvjdglvbjpwwc0xmdiyodqw)
- Prefer an original studio or distributor wallpaper download. Authentic landscape key art or a verified film still can serve as a wallpaper when its permitted use and quality fit. Exclude TMDB artwork and metadata, including mirrors with TMDB provenance. Reject generated art, upscales, thumbnails and images whose provenance or exact title cannot be verified. Prefer spoiler-free imagery. Record the source page, original asset link, asset type, published credit, decoded pixel dimensions, verification time and permitted use.
- Start with a proposed native minimum of 1920 × 1080 for landscape desktop wallpapers. Prefer a larger original when available. Give every movie card a link to the verified original or to its source page with access to that original. Embed, thumbnail or cache an image only where allowed for the use. Use the source page when the publisher allows page linking only or offers the original through that page. If the asset cannot be verified or accessed on permitted terms, keep the candidate pending and show fewer recommendations. Check approved source domains and redirects and enforce size and decoded pixel limits before processing any remote image. [Example official wallpaper page](https://wbpinewmedia.warnerbros.com/tdkr/mobile/index.html). [Example editorial-only press kit](https://letgomovie.com/press)

## Provider acceptance

For market/IPO data, Moctale, Reddit, cinemas, music, shopping and jobs, document the official source and allowed access, covered data, refresh and rate limits, costs/quotas, freshness marker, retry rules and manual fallback. Provider licences and public-site availability must be checked before automation. Keep private data outside any source test and use verified static fixtures for repeatable test cases. For movie evidence, validate Moctale access and sample coverage for official runtimes and qualifying artwork before enabling automation. Support permitted manual evidence entry during the provider review.

For the first Indian equity slice, use locally imported permitted end-of-day data and keep manually entered holdings and fills local. The [NSE market-data portal](https://data.nseindia.com/raw-data) and [daily reports](https://www.nseindia.com/all-reports) list potential manual download sources. Verify scope, terms and actual file format for the selected input. `yfinance` is an unofficial Yahoo Finance client. Before enabling it, document permission for the intended automation under the applicable terms, verify representative symbol coverage and sessions, compare closes and corporate actions with reference files, and test missing or rate-limited responses. Maintain the manual path whenever any of those checks fails. [yfinance upstream](https://github.com/ranaroussi/yfinance). [Yahoo India terms](https://legal.yahoo.com/in/en/yahoo/terms/otos/index.html)
