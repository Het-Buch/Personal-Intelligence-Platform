# Technical requirements

**Design baseline · 14 December 2026**

[PRD](../product/PRD.md) · [Architecture](../architecture/ARCHITECTURE.md) · [Workflows](../design/FLOWS.md) · [Memory](MEMORY.md) · [Tooling](TOOLING.md)

The [full system stack](SYSTEM_STACK.md) lists every technology with its job and phase.

## Local runtime and deployment

| Layer | Proposed baseline | Condition for expanding |
|---|---|---|
| API and logic | Python, FastAPI, Pydantic request and adapter models, and deterministic finance calculations | Add services when measured throughput, isolation, or change ownership calls for it. |
| Persistence | Local PostgreSQL, migrations, separate schema ownership and application roles | Add partitioning, replicas, sharding or external storage when profiling or recovery needs justify them. |
| Scheduling | Windows scheduling or a local runner that reads and claims durable job records | Evaluate Redis/Celery when concurrency and restart tests justify a broker. Kafka and pub/sub need a concrete independent-consumer, replay, ordering or throughput requirement. |
| Local development | Project-local venv/ on Windows. A container environment remains optional for reproducibility. | Pin a supported Python version and dependencies once the first application slice is authorised. |
| Client | Private responsive web/PWA planned after requirements and system design. API workflows can be demonstrated locally before rich UI. | Choose frontend framework and mobile access based on actual sharing and device needs. Validate the HTTPS and device requirements before remote access. |
| Deployment | Run and verify on the owner's existing laptop. Keep private processing local. | Consider a separate open-source deployment only on existing owner-controlled hardware with a demonstrated need. |

The stack follows [D-042](../architecture/DECISIONS.md). Run release checks on the laptop before each commit and in GitHub Actions after each push. Run optional packaging with open engine components such as Moby or Podman on Linux if needed. The laptop follows its power state. On resume or startup, reconcile interrupted work and catch up without duplicate reports.

Railway stays out under D-042 because its Free plan has no scheduled jobs. Keep private inputs and private processing on the laptop.

## Data and storage contracts

| Record families | Required fields and integrity |
|---|---|
| Identity and permission | User/workspace identity, role, scope, resource ownership and expiry. Foreign keys and write guards prevent cross-owner associations. |
| Import and evidence | Owner, source identifier, content fingerprint, parser version, data time, observed time, validation state and retained evidence reference. Staged data expires under the retention policy. |
| Market and holdings | Canonical Indian instrument and exchange identity, lots, signed whole-share quantities, INR amounts, cash and corporate-action events. Use decimal arithmetic. Preserve event and adjustment provenance. |
| Decisions, outcomes and alerts | Owner/domain, evidence refs, output state, rule version, freshness, trace/job ID, effect dedupe key, timestamp and successor link. Record observed outcomes separately. |
| Jobs and approved actions | Key, scope, state, attempt, lease, retry time, approval version, recipient, completion evidence, last error class and timestamps. Database uniqueness is scoped to the correct business operation. |
| Personal data and memory | Scoped threads, preferences and feedback. Corrections and deletion propagate to derived indexes. Domain ledgers are canonical. |

Use the ignored `private-data/` directory for local private imports and exports. Keep it out of the code graph, review packages, fixture discovery and external tool inputs. Limit access to the owner's operating-system account and permitted local services.

## Product AI model choice

The model and provider selection is open in [D-031](../architecture/DECISIONS.md). Start with deterministic finance and permissions rules and use a model only where it adds measurable value. Compare the model-free baseline with eligible openly licensed local models using the same fixture set. Record ranking or summary quality, incorrect claims, privacy exposure, response time, laptop RAM and worst-case recurring cost. Verify license and required model artifacts separately from the runtime. Keep a working model-free fallback before enabling a model. Movie taste and job matching need either the chosen model or a rule-based fallback, such as ranking titles by closeness to those the owner rated 8 or higher.

If model use earns a place, route routine summaries to the smallest model that passes the task checks and reserve larger models for cases that benefit. Cache only eligible inputs with owner scope and a freshness policy. Evaluate LiteLLM's self-hosted open core for per-user usage tracking and budgets for eligible local models. Enforce the owner's hard limit before dispatch, including concurrent requests, retries and fallback routing. Stop model calls when the budget cannot be checked. Verify gateway controls independently and keep external model endpoints out of the runtime configuration. [LiteLLM shared budgets](https://docs.litellm.ai/docs/proxy/shared_budgets).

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

Use explicit states for queued, running, retryable, succeeded, failed and cancelled work. Use awaiting-approval where the workflow requires it. Claim in a transaction and use a scoped lease. A timed-out worker loses the lease and cannot publish a stale result. Make import and report effects idempotent through unique business keys and one transaction for result and delivery intent. Reconcile unknown external outcomes before retrying them. Keep the native Windows runner as the local baseline. Evaluate supported Redis Open Source 8 or later under AGPL-3.0 with Celery in a supported Linux environment. [Redis licensing](https://redis.io/legal/licenses/). [Celery platform support](https://docs.celeryq.dev/en/stable/faq.html#does-celery-support-windows). The candidate broker path is Web/PWA → FastAPI → Redis → Celery worker. Persist job state and business effects in PostgreSQL. If the API stops after committing a job and before enqueueing it, recover dispatch by scanning durable queued jobs or using a transactional outbox. If adopted, verify `task_acks_late`, worker-loss settings, redelivery and retry caps against the pinned versions. Test a worker-child exit, loss of the entire worker, and a crash after a database commit. Late acknowledgement alone leaves some worker-loss cases acknowledged. [Celery task configuration](https://docs.celeryq.dev/en/stable/userguide/configuration.html#task-reject-on-worker-lost)

Set timeouts per external adapter. Retry transient failures with capped exponential backoff and jitter. Tenacity is the Python candidate for bounded adapter retries. Set an overall attempt budget so adapter retries and job retries cannot multiply unchecked. [Tenacity](https://tenacity.readthedocs.io/en/latest/). Surface deterministic validation errors immediately. Use small batches, rate limits, indexes matching access patterns and cache keys scoped by owner and freshness. Redis or a shared cache is optional. Caches carry invalidation rules and cannot decide access. Track read latency, schedule lag, queue age, errors, memory and database size on the reference laptop. Set numeric targets after measuring the baseline.

Map CAP and consistency to a real boundary. Access, permission changes, ledger writes and approval state require consistent authoritative reads and writes. A disconnected external source may leave dated read-only results available.

| Scaling mechanism | What would justify it |
|---|---|
| Indexes and caching | Start with measured query plans and indexes. Cache repeatable reads when latency or provider quotas justify it. Key private entries by owner and freshness. |
| Concurrency and rate limits | Bound local job concurrency and per-provider request rates. Verify job lag, contention and owner isolation before adding workers. |
| Load balancing and CDN | Consider an API load balancer when more than one healthy replica is needed. Consider an openly licensed, owner-controlled caching proxy for public static assets when delivery measurements justify it. |
| Replication, partitioning and sharding | Choose replication for a defined availability or read-capacity need. Consider partitioning or sharding after indexing and capacity measurements show the next bottleneck. |
| Kafka, pub/sub and microservices | Consider a broker for independently consumed events with replay, fan-out or throughput needs. Split services when a measured scaling, isolation or release requirement warrants a separate deployment. |

## Security and verification

- Require two-step login for the private app before release. Keep broker and external-service passwords out of storage. If the app uses a password, store only a salted password hash.
- Check resource and action permissions in the API, workers, downloads, and exports. Enable PostgreSQL RLS for private owner-scoped data. Give API and worker roles neither ownership nor bypass privileges and isolate the migration role. Test read, insert, update and delete policies with two synthetic owners. [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
- Use input schemas, approved file types/limits, restricted local folders, secrets outside source and client bundles, owner-scoped traces, encrypted backups, and least-privilege tool credentials. Remove identifiers and raw private contents from test fixtures and logs.
- Use the OWASP Top 10 for LLM Applications as a threat checklist, including prompt injection. Treat external content as data. Validate tool inputs with Pydantic and recheck least-privilege permissions at execution. Require approval for email to anyone other than the owner and for deleting source files. Keep audit trails and enforce revocation and the kill switch. Keep secrets in approved OS-backed storage. Before enabling code execution, test a sandbox with restricted networking and narrow access to files and secrets. Use a verified local isolation tool if code execution is separately approved. Hosted sandbox services stay outside the stack. [OWASP GenAI Security Project](https://genai.owasp.org/llm-top-10/). [FastAPI request validation](https://fastapi.tiangolo.com/tutorial/body/).
- Keep model routing and prompt evaluations measurable. Trace each model and tool call with a run ID, timestamp, status, duration and usage where available. Redact private inputs and outputs before export. Evaluate self-hosted Langfuse core for traces and the local promptfoo CLI for versioned evals. Run regressions and security checks through reviewed local release scripts before each commit, and in GitHub Actions after each push as allowed by [D-042](../architecture/DECISIONS.md). [Langfuse masking](https://langfuse.com/docs/observability/features/masking). [Promptfoo in CI](https://www.promptfoo.dev/docs/integrations/ci-cd/).
- Track authorisation, dedupe, arithmetic and rollback/recovery regressions in executed tests. Keep security scans bounded to the owned application and chosen environment. Use reviewed open dependencies for release verification. See [tooling](TOOLING.md) and [release stages](../planning/IMPLEMENTATION_PLAN.md).

## Proposed equity decision contract

- Compare Indian equities with Nifty 50 total return using matching INR periods and dividend treatment. Identify gross index performance separately if comparing it with net realised portfolio returns. Set the uncertainty and expected-advantage criteria before evaluating held-out data. Validate those criteria before enabling Buy or Add. [Nifty total return](https://www.niftyindices.com/resources/index-concepts/total-return-index).
- A rejected new-buy test is not sufficient to sell a holding. Evaluate explicit exits, concentration, thesis evidence and post-tax alternatives. A falling-price Add needs a fresh entry range and a documented test that the recent results still support the thesis. Set position and loss budgets before sizing.
- For each owner and canonical stock, headroom is ₹3,000 minus the cost basis of shares still held and pending buy amounts, before charges. Combine the same stock across accounts and exchange listings. Buy size is `floor(min(headroom, free cash after estimated charges) / highest price in the entry range)`, with a minimum of 0. Exposure and risk limits can lower it further. Revalidate holdings and pending commitments before publishing a quantity. The ₹3,000 limit is one owner setting and no rule or model output can raise it. Keep realised costs, taxes and fills separate from estimates. Record recommendation revisions when verified evidence or owner risk constraints change.
- For each call, freeze decision time, benchmarks and forecast assumptions before observing outcomes. Define the 30, 90 and 180 day checks as calendar checkpoints using the first eligible market close on or after each date. Keep realised results, hypothetical signal outcomes and wait or sell counterfactuals separately labelled. Show missed outcomes and portfolio-level benchmark underperformance without silently dropping calls. Reconcile the scoring method on held-out fixtures before publication.

## Proposed expense contract

- **Record.** Store owner, account alias, last four digits, date, amount, direction, balance after, reference, cleaned payee, type, category, source-file fingerprint, row number and review status. Use exact decimals in INR. Types are spending, income, own transfer, investment, card bill payment, refund, fee and cash withdrawal.
- **Same transaction.** Treat two rows as one when account, date, amount, direction and reference match. Without a reference, compare the running balance. Different references or balances mean separate transactions. Send the rest to review.
- **UPI exports.** These carry no running balance. Match each row to its bank payment by date, amount and reference, then add the payee detail. A row with no bank match waits for review and is not counted twice.
- **Transfers and card bills.** Pair equal and opposite amounts between the owner's accounts within 3 days. Pair a card bill with its card statement so purchases count once. Until that statement is imported, count the payment as card spending with details missing.
- **Cash.** Count a cash withdrawal as cash spending. Cash spending entered by hand explains part of a withdrawal and does not add to it.
- **Refunds.** Pair a refund with a purchase from the same payee in the previous 90 days for the same or a larger amount. Keep an unpaired refund out of income and show it for review.
- **Recurring payments.** Require the same payee, amounts within 10% and a regular gap, seen three times for monthly payments or twice for yearly ones.
- **Usual spending.** Use the median of the last 3 to 6 full months so one unusual month does not distort it. With fewer than 3 full months, withhold safe to invest unless the owner sets the money kept aside by hand.
- **Safe to invest.** Publish `max(0, balance - expected outgoings before the next income - money kept aside)`, summed over confirmed accounts, with its as-of date, expiry, status and version. Expected outgoings are bills due plus usual spending for the days left. A missing account statement makes the status incomplete. Investments subtracts each later buy, pending buy and IPO block once.
- **Files.** Build one parser per bank format, starting with the owner's bank. Reject an unsupported file with a clear message and offer CSV import. Treat all statement text as untrusted data.

The 3-day, 90-day, 10%, 35-day and 3-month values are proposed starting points. Check them against synthetic statements before using real ones.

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

- Start discovery from Moctale's public editorial and new-title listings. Use permitted manual curation or pasted links until automated access is verified. Netflix Tudum's release listing is a secondary discovery source for Netflix titles. Check region before claiming local availability. [Moctale discovery](https://www.moctale.in/). [Netflix Tudum](https://www.netflix.com/tudum/articles/new-on-netflix).
- Resolve identity by title, year, work type and, where needed, director or language. Put a Moctale link on every card. Use the matched title page once confirmed. Until then, use a **Find on Moctale** web search for the title and year that opens in the owner's browser. Show taste-ranked cards with **Score not checked** and without a numeric Meter claim. Verify the title and release year before a card appears. [Example Moctale title page](https://www.moctale.in/content/96-2018).
- A Keep request attests **Perfection + Go For It > 80%** for that owner and title, with the Moctale page URL when one is matched. Store its source, timestamp and shortlist revision. Preserve an owner-confirmed value if voluntarily supplied, with its provenance. Never fabricate a value or label it as automatically verified. An optional supplied score at or below 80 invalidates the attestation. Replaying Keep cannot duplicate the watchlist item.
- Verify year and official runtime against a film's studio, distributor, authorised streaming service, or official classification record. Preserve cut, territory where relevant, source, as-of time and the precision the source publishes. If runtime evidence is missing or conflicting, show `Runtime unavailable` and retain the card. For shows, label verified season or episode duration when available. [CBFC search](https://www.cbfcindia.gov.in/search-film.php). [BBFC cuts and runtimes](https://www.bbfc.co.uk/release/blade-runner-final-cut-q29sbgvjdglvbjpwwc0xmdiyodqw).
- Prefer original studio or distributor artwork and a source link. Keep the proposed native desktop minimum of 1920 × 1080 for a high-resolution wallpaper. Exclude TMDB, generated art, upscales and unverifiable copies. Embed or cache images only when permitted. Otherwise use a permitted source link when available or leave the artwork slot empty. Validate provenance, dimensions and safe decoding before use. Missing wallpaper leaves eligibility intact. [Official wallpaper example](https://wbpinewmedia.warnerbros.com/tdkr/mobile/index.html).

## Provider acceptance

For market/IPO data, Moctale, Reddit, cinemas, music, shopping and jobs, document the official source and allowed access, covered data, refresh and rate limits, costs/quotas, freshness marker, retry rules and manual fallback. Provider licences and public-site availability must be checked before automation. Keep private data outside any source test and use verified static fixtures for repeatable test cases. For movie evidence, validate Moctale discovery access and sample title-link matching before automating discovery. Measure runtime and artwork coverage separately as optional enrichment. Support permitted manual evidence entry during the provider review.

For the first Indian equity slice, use locally imported permitted end-of-day data and keep manually entered holdings and fills local. The owner saves the daily price file in `private-data/prices/` and the scheduled run imports new files without further steps. The [NSE market-data portal](https://data.nseindia.com/raw-data) and [daily reports](https://www.nseindia.com/all-reports) list potential manual download sources. Verify scope, terms and actual file format for the selected input. For any future automated source, verify rights for the intended use, compare closes and corporate actions with reference files, and test missing or rate-limited responses. `yfinance` stays outside the current stack. Its client license is separate from data access rights. [yfinance upstream](https://github.com/ranaroussi/yfinance). [Yahoo India terms](https://legal.yahoo.com/in/en/yahoo/terms/otos/index.html)
