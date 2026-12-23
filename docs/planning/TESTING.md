# Testing and release evidence

**Design baseline · 14 December 2026**

[PRD](../product/PRD.md) · [Implementation plan](IMPLEMENTATION_PLAN.md) · [Versioning](VERSIONING.md) · [Task register](TASKS.md)

Testing earns confidence at a particular boundary. Start with tests that would catch a wrong financial result, unauthorised data access, duplicate action, failed recovery or misleading output. Add specialized tooling once its boundary exists. All required checks must be runnable within the ₹0 recurring budget.

## First milestone checks and why they exist

| Layer | Use | Why |
|---|---|---|
| Unit tests | pytest for deterministic calculations, freshness guards, eligibility, normalisation, retry policy and access-policy decisions | Catch precise rule errors in small cases. Include zero and negative values where valid, whole-share quantities at the ₹3,000 stock limit, INR decimal rounding, stale timestamps and exact thresholds. |
| PostgreSQL integration | pytest against a disposable local database using actual roles, policies, constraints, transaction boundaries and migrations | A mocked repository cannot prove database enforcement, concurrent claim behaviour, unique import keys, owner isolation, rollback or repeatability. Seed two synthetic owners even for a single-owner pilot. |
| Local end-to-end | Exercise the normal import → confirmation → report → verification workflow against the actual local application and database, using a versioned synthetic fixture | Proves the pieces connect and the owner sees the correct result. Assert both the response and persisted state. |
| Failure and recovery | Stop or interrupt a controlled job run, replay a request, resume a missed local schedule, simulate stale data or provider failure, then inspect the resulting state | Proves recovery and catches false success, double-reporting, orphan jobs and stale recommendations. |
| Architecture and documentation checks | Check local links, requirement coverage, diagrams and accepted constraints. Independent review challenges requirements and design decisions against concrete counterexamples | Keeps the written design internally consistent and helps catch forbidden dependency paths before implementation. Document checks and design review have different evidence. |

Start with synthetic data. Use a small set of fixtures for two owners, dated prices, repeatable holdings imports, duplicate requests, a demonstrably stale input, and recovery after interruption. Test with injected clocks and stubbed provider responses so core results are repeatable. Separately smoke-test permitted provider integrations when they are selected.

## Test types by starting phase

The phase is the first runnable use of each type. Extend the same coverage as each module lands.

| Test type | Starts | First application |
|---|---|---|
| Unit | Phase 1 | Deterministic calculations, validation and policy decisions. |
| Integration | Phase 1 | PostgreSQL roles, migrations, transactions and job claims. |
| Functional | Phase 1 | Synthetic flow through the real local API and database. Add browser checks as screens land. |
| Security | Phase 1 | Secrets, dependencies, static Python checks and permissions/RLS. Add bounded OWASP ZAP before network access in Phase 7. |
| Performance | Phase 1 | Laptop timing, memory, queue lag and recovery benchmarks. |
| Property-based | Phase 1 | Import replay and core policy invariants. Add the money invariants as those workflows land. |
| Data validation | Phase 1 | Versioned schemas and error previews for synthetic inbound files. |
| Contract | Phase 1 | Tests generated from the OpenAPI spec and versioned format fixtures for inbound adapters. |
| Regression | Phase 1 | Reproduce bugs and retain reviewed synthetic snapshots as the reports and cards land. |
| User acceptance (UAT) | Phase 1 | Owner runs and signs off the applicable script at the end of every phase. |
| A/B and model evaluation | Phase 4 | Offline comparison and shadow mode for stock and expense rules. Phases 5–6 add live interleaved comparison for movie, music and job rankings. |

## How the checks run

- **Property-based.** Use Hypothesis with pytest. Generate holdings, pending buys, order prices, fees, dividend receipts, evidence gaps and repeated import sequences. Preserve failing examples as reproducible regressions.
  - A proposed buy keeps cost-basis principal plus pending and proposed buys within ₹3,000. An existing over-cap position gets zero new shares. Quantity is a whole, nonnegative number of shares.
  - The sell floor is at or above dividend-adjusted break-even for the same retained lots and charges. A trailing exit level never ratchets down within the same active trail. Test any approved split or new holding as a separate state transition.
  - Locked dividend credit stays nonnegative and never exceeds confirmed net receipts attributable to the retained shares. Replays, partial sales and window rollovers conserve eligible credit without counting money twice.
  - Incomplete coverage yields no positive investable cash from the cash summary. Replaying an identical import leaves committed rows, balances and downstream effects idempotent.
- **Inbound data validation.** Check every inbound file, including prices, indices, statements and holdings, against a declared, versioned schema before staging data rows for confirmation. Check required columns, types, decimal ranges, dates and time zones, currency, duplicate keys and the applicable exchange session calendar. Use strict Pydantic schemas at API boundaries. Evaluate Pandera for tabular checks against the same fixtures and keep the existing bounded parser and explicit validators if it adds no value. Show every rejected or duplicate input in the import preview with a file or row location and reason. For an invalid row, stage only a non-confirmable preview error record. Only validated rows can become canonical records or affect balances.
- **API and provider contracts.** Generate positive and negative API checks from the versioned OpenAPI document and run them against an isolated app with synthetic state and external adapters disabled. Compare request and response schemas and declared status codes. Evaluate Schemathesis against the Phase 1 API, with bounded runs and fixed replay cases for CI. Keep versioned provider format fixtures and replay them through the same parsers used by the app. Exercise explicit ownership and RLS cases separately against PostgreSQL.
- **Security checks.** Run gitleaks, pip-audit on the pinned Python dependency set, and application permission and PostgreSQL RLS tests locally and in GitHub Actions. Evaluate Bandit for the Python static security check, then run the same qualified ruleset in both environments. Record scope, confirmed findings and reviewed exceptions. An unavailable dependency audit is recorded as blocked. Limit the free public advisory lookup to public package names and versions. Run the bounded OWASP ZAP check against the isolated owned application before network access and at the applicable release gate, with synthetic data and third-party calls disabled.
- **Regression.** For every bug fix, first add a test that fails for the observed behavior and passes after the fix. Keep reviewed snapshot outputs for the daily report, stock decision card and cash summary. Use synthetic fixtures and fixed clocks, inputs and ordering. Review any snapshot change against the approved business rule and rerun the full regression set before each release.
- **A/B and model evaluation.** Starting in Phase 4, compare the current and proposed stock and expense rules on identical point-in-time history, then run challengers in shadow mode. In Phases 5–6, interleave eligible picks from the current and proposed movie, music and job rankers in one unlabelled list. Attribute explicit Keep, rating and Save feedback to the proposing ranker. Use the existing holdout and pass marks for promotion. See [comparison rules](EVALUATION.md#champion-and-challenger-comparisons).

## Add these when the feature exists

- **Browser and accessibility.** Use Playwright or a verified browser tool for login, imports, charts, keyboard navigation, smaller layouts, form error recovery and approvals. Inspect backend state after a browser action. This proves the UI invokes the real flow.
- **Provider contracts.** Use format fixtures and a tightly scoped live smoke test for an approved adapter. Check schema drift, missing fields, timestamps, quotas, rounding and permission assumptions. This catches failures local code cannot control.
- **Finance backtests.** Use versioned point-in-time data and fee and lot fixtures for the phase in scope. Validate MACD, RSI and the other accepted features against independent reference values and exercise warm-up, flat prices, missing bars and corporate actions. Use chronological walk-forward splits. Exclude training examples whose outcome window overlaps the evaluation period. Use only inputs known by the decision time, including historical instrument eligibility and delistings where relevant. Set minimum out-of-sample observations, net performance and risk criteria before evaluating the holdout. Simulate execution from the next eligible session with costs, spreads or slippage as applicable. Report results against the simpler rule and benchmark and reconcile metrics with independent totals.
- **Recommendation and policy evals.** Add fixed examples before a model can affect recommendations or tools. Cover correct abstention, stale evidence, permission boundaries, untrusted external text, context isolation and output shape. Consider promptfoo once eval cases are useful. The final money and permission decisions remain deterministic. Use the [evaluation gates](EVALUATION.md) for baselines, holdouts, metrics and rollback.
- **Packaged mobile security.** Use MobSF if a native or packaged mobile artifact exists.
- **Performance and recovery.** Measure timing, memory, schedule lag, queue age, and data size on the actual laptop with expected data. Verify backup restore and migration recovery before trusting a private dataset to the system. Add sustained-load tests when real service or worker thresholds are at risk. Freeze [pilot thresholds](EVALUATION.md#laptop-trial) before the first measured run.

## Slow and interrupted connections

Use a repeatable browser profile of 400 kb/s down, 150 kb/s up and 400 ms round-trip latency at a 390 px viewport. Test a cold visit and repeat visit, then interrupt connectivity for ten seconds during a read and during an applicable submission. Record the request timing and bytes, first usable content, visible state and actual server-side effect count. The initial cold-load target is five seconds for core navigation and readable content under this profile. Measure optional assets separately.

| Surface | When | Required result |
|---|---|---|
| Local app and external providers | Phase 1 synthetic boundary checks, then the real local flow in Phase 2 | Disable internet access while keeping loopback reachable. Local routes, imports and stored reports continue. Sluggish adapters time out within their budget. Stale or unavailable inputs remain clearly dated and cannot produce an actionable result. |
| Private web/PWA | First screen, then Phase 7 release | Main navigation remains usable while optional assets load. Dropped reads show an explicit connection state. A dropped mutation acknowledges no success without a receipt. Drop the response after a write commits and advances the revision. After reconnect and re-authentication where required, the original receipt confirms success and the write has one effect. An uncommitted replay must meet the current revision and permission checks. Verify private data is absent from persistent browser storage. |
| Public portfolio | Phase 8 release | Projects, profile and contact details remain readable while optional images, fonts and scripts are slow or unavailable. An enabled contact form preserves in-page input after a drop, shows what is known and reconciles a retry without duplicate submission. Test cold and repeat loads. |

## Release checks for tool eligibility

Record the license and edition of each pinned addition, required services and tested local execution. Run the baseline without paid endpoints or trial credentials. Record the scope and outcome of applicable [launch requirements](../product/PRD.md#launch-requirements) for the private app and public portfolio separately.

## Required boundary cases

| Case | Expected evidence |
|---|---|
| Import or schedule invoked twice | One committed result and one notification intent. Show both attempts and the same business result. |
| Two workers contend for one job | One valid lease and at most one committed effect. An expired lease cannot publish an old result. |
| The broker path loses the API between the job commit and enqueue | Recover dispatch from durable state. Verify one business effect after replay. |
| A model request exceeds the owner budget, or a retry races with another call | A hard limit blocks excess dispatch. The check includes retries and fallback attempts, and the model-free path remains available. |
| A traced call includes a private identifier, statement field or secret | Drop the sensitive field before writing any local or external trace. Preserve only allowlisted operational metadata. |
| Stale price or halted provider | Last validated value stays readable with a timestamp. Price-dependent action is withheld and reason is visible. |
| An entry range is touched, the owner records a later fill, a holiday falls within the holding window, or the window expires | A touch alone creates no holding. The recorded fill starts the clock at the next exchange session. Holidays are excluded. Expiry prompts reassessment, with any exit recommendation tied to a recorded condition. |
| The setup range is touched before publication or a price-based exit threshold appears on the fill-day bar | The pre-publication touch cannot trigger the setup. The fill-day bar cannot trigger a price-based exit from its high or low. Both checks begin with the next full eligible session. |
| A displayed entry boundary falls near an exchange tick | The stored boundaries are valid for the exchange. The displayed boundaries match the prices used for eligibility. |
| A daily bar crosses both a target and adverse level, or gaps through a level | Flag unknown intraday order or uncertain execution price. Backtests use a documented conservative assumption and never record a simulated price as a verified fill. |
| Another synthetic owner's resource referenced through a normal application route or database role | No record is returned or changed. The test demonstrates both application and RLS enforcement. |
| Approval revoked, expired or request changed | The attempted effect is blocked before the external adapter call. An audit record explains why. |
| Provider reports success but the local response is lost | Reconcile using provider evidence or require manual review before the adapter sends again. |
| Taste-matched film has an unchecked score or optional artwork/runtime is missing | The card stays visible with Score not checked and a Moctale link. Omit unverified movie details. Without a confirmed title page, the link opens a Find on Moctale search for the title and year. |
| Owner checks a score of 80% or below, no score, conflicting evidence, or 45% + 36% | Only Keep attests an above-80% result. The owner leaves the first three cases unchecked or discards them. For the passing case, the app records the owner confirmation when Keep is selected. A supplied contradictory numeric value cannot be saved as a pass. Repeat Keep makes one saved item and leaves watch status unchanged. |
| Re-release, remake or different cuts, or an upscaled, restricted or TMDB image | Match the correct title. Show runtime only for the verified edition, with source precision. Use permitted artwork links only. Missing enrichment leaves the movie visible. |
| Owner discards one film with a reason, another without, and ignores the rest | Record only explicit outcomes. Test reason-specific effects for Low score, Already watched, Not my type and Not now. No reason stays unknown, and unanswered cards have no preference effect. |
| Owner opens app, calls its normal APIs, or inspects its client bundle | The UI can show title fit and submitted feedback. Internal learning notes, inferred traits and weights are absent from owner-facing navigation and responses. |
| Relative strength cannot be assessed, a holding fails a fresh-buy screen, or a moderate case has room for several shares | Withhold new capital when required evidence is missing. Assess a holding against the applicable exit rules. Keep the supported size within cash and principal headroom. |
| A stock costs ₹2,500, ₹100, ₹3,000 or ₹3,001 with zero prior exposure and enough cash after charges | The cap allows 1, 30, 1 or 0 shares. The last case returns Wait. |
| A stock entry ranges from ₹98 to ₹102, or the current holding cost and pending buys already total ₹2,500 | Use ₹102 per share for the entire range. With zero prior exposure the cap permits 29 shares. With ₹2,500 already committed, the cap permits 4 shares at ₹102. Reconcile listings and accounts before applying the cap. |
| ₹2,000 is already in a ₹500 stock and enough cash is free | At most 2 shares fit. A moderate case can get 1 share or Wait if another rule blocks it. Principal remains within ₹3,000. |
| A holding cost ₹2,000 and is now worth ₹3,500. The proposed entry is ₹100 and free cash is ₹1,000 with ₹5 in estimated charges | Cost basis leaves ₹1,000 of cap headroom. Cash after charges limits the buy to 9 shares. |
| An IPO lot costs ₹14,800 with ₹30,000 safely investable, or an allotted holding exceeds the stock cap | Recommend at most one lot per issue even when two are affordable. With only ₹10,000 safe to invest, withhold the application. Record actual allotment and block further stock buys while principal is at or above ₹3,000. |
| A holding already has ₹8,000 in it | Return no Buy or Add. The limit alone creates no Reduce or Sell. |
| Sector exposure grows across several positions, and a heavy sector moves to high vulnerability after results | Publish dated sector weights and risk factors. Use a smaller quantity and warning for eligible heavy sectors. Return Wait when a heavy exposure is highly vulnerable. Refresh monthly and on results. |
| Similar-quality ideas have different exposure, or stocks across sectors share a major input or customer | Prefer the less-represented exposure. Aggregate related risk as a group without inflating the sum of sector weights. |
| A price falls into the proposed entry zone while still making lower lows, or an underwater stock later stabilises | Return Wait for a new buy while the decline continues. Keep Hold on the existing position. Re-evaluate any recovery add after current results, stabilisation and all fresh-buy gates pass. A broken thesis blocks the add. |
| A broken thesis or a target hit below the effective sell floor | Below the effective floor show Hold and recovery or Exit at break-even. At the effective floor an independently supported exit can qualify. Keep serious-risk alerts and recorded manual exits distinct. |
| Trailing dividend yield on cost is 0.99% or exactly 1%, then rolls below 1% | At 0.99% record the cash without qualifying it. At 1% lock eligible credit once. A rolling window or dividend cut keeps that credit for retained shares. A receipt correction creates a new calculation and leaves earlier evidence intact. |
| Verified purchase cost ₹3,000, locked net dividends ₹150 and assumed sell fees ₹10 | Effective sell floor is ₹2,860 and price-only break-even is ₹3,010, assuming valid ticks. With an independent exit trigger, ₹2,900 is eligible and ₹2,859 is below the floor. The same eligible close and lot scope cannot score as underwater. |
| The owner sells completely, then considers the same stock again | Require new evidence, a fresh setup and conviction-based sizing under the current cash and exposure revision. |
| The 180-day assessment close meets the effective sell floor while the price-only figure is higher | Use the same lot scope and effective floor for both outcomes and the sell rule. Close the underwater spell and record no new long-loss failure. Preserve historical assessments and evidence coverage. |
| Replay an equity job, correct a price, and publish a watchlist setup or holding review | One equity detail per decision revision, with exact typed links and immutable prior output. Verify range ordering, expiry, warning basis, all-in trade break-even and withholding when evidence is missing. |
| Run the monthly sector review and replay a results-triggered review in the same month | Keep both review identities and deduplicate the replay. A late input cannot revise a historical decision. Reject unsupported or incomplete favourable risk. Prevent cross-owner evidence or exposure-group links. |
| A stock trades on two exchanges, shares an input with stocks in two sectors, or a group member is corrected | Count one canonical security per group revision. Preserve the exact prior group for historical calls and the current revision for new sizing. Keep group weights separate from mutually exclusive sector totals. |
| Import the same dividend through two permitted sources and then record a split and partial sale | Keep one confirmed economic payment, reconcile net receipts to entitled lots and prorate the retained entitlement without counting the cash twice. Verify 0.99%, exactly 1%, incomplete coverage, and the trailing-window boundary. Use retained shares' locked credit for the effective floor. Retire sold shares' credit and keep price-only break-even informational. |
| Crossing, missing close, flat position and repurchase around days 179, 180 and 181 | The first verified below-floor day is day zero. Equal to the effective floor closes as recovered, including after a newly qualified credit. A sale and repurchase starts a fresh history. Missing or left-censored data stays unknown. Record a long-loss failure after 180 continuous verified calendar days. Keep actual and hypothetical paths distinct. |
| A daily summary is ready at 2 am, a private figure enters a template, or another recipient is selected | Send only fresh, allowed fields to the verified owner under current settings. Suppress unsafe content. D-042 excludes other recipients on this channel even with action approval. |
| A logged Buy, Add, Hold, Reduce, Sell or Wait reaches a follow-up checkpoint | Preserve all records. Distinguish held, hypothetical and counterfactual results, use matching benchmark windows and flag unavailable evidence and underperformance. |
| Folder or pasted list includes two encodes of a film, multiple episodes, a remake or an ambiguous name | Preview the original inputs and proposed titles, year and type. Allow corrections before save. Dedupe confirmed works without merging remakes or dropping episode identities. Repeat scans preserve corrected identities and ratings. |
| A file appears while the laptop sleeps, a folder becomes unavailable, or a junction leads outside the grant | Discover new in-scope names once on resume, stage them for review, and leave prior records intact. Verify no media files are opened, linked directories are skipped, and revoking a grant prevents queued or running scans from publishing discovery results. |
| Owner saves a mark or score, or imports old ratings with a conflicting value | An unmarked import stays unknown. Not watched changes status without reinforcing or penalising taste. Validate scores from 0 to 10, apply committed feedback to the next run, prevent stale concurrent results from becoming current, and require confirmation before replacing a conflicting field. |
| Owner reviews a watched film, then edits or deletes the review | Preserve the private film verdict and recommendation fit when supplied. Repeat submissions are safe. Future ranking reflects the new feedback, and corrections or deletion reverse obsolete derived effects. Hard eligibility still applies. |
| Two statements overlap, or two real ₹200 payments to one payee fall on the same day | The overlap counts once. Both real payments stay. A pair that cannot be told apart goes to review. |
| Closing balance does not match the rows, or a statement-file password is wrong | Mark the import incomplete, name the problem and retain prior history but invalidate current sizing when coverage is uncertain. Store no password. |
| A UPI export covers payments already in the bank statement | Payee detail is added to the matching bank rows. Spending totals do not change. |
| A card bill is paid from the bank, with and without the card statement imported | With the card statement, its purchases count once and the payment is not spending. Without it, the payment counts as card spending with details missing. |
| Balance ₹60,000, ₹5,000 of bills and usual spending left before the next income, and ₹12,000 usual essential spending a month | Keep ₹36,000 aside and publish ₹19,000. A ₹2,500 buy after the statement date leaves ₹16,500 for stocks. |
| Fewer than 3 full months are imported, or the last statement is 36 days old | Withhold the figure, or mark it out of date. The stock rules return Wait for new buys and give the reason. |
| Expense summary corrected after allocation was computed | The old allocation is invalidated, and the re-run counts each commitment once. |
| An IPO reserve and a buy are absent from the expense summary, then the buy completes and the summary is corrected | Deduct the IPO reserve and the buy once each. After completion, count the buy as a completed purchase. When the corrected summary includes it, invalidate the old allocation and remove the separate deduction for that buy. |
| A permitted source becomes unavailable or reaches its quota | The app reports the condition and uses its local or manual fallback. No charge is initiated. |
| Two decisions each require ₹2,500 and only ₹3,000 is free | At most one joint item. Replacing it invalidates the previous plan. Exercise an equity and an IPO together, concurrent refreshes and the same stock on alternate exchanges. |
| Cancel, then receive a delayed fill or a conflicting replay | No capacity is restored twice. Affected sizing remains blocked until the actual order, holdings and ledger agree. |
| Reject an expense suggestion at ₹100 monthly, then observe ₹119 and ₹120 | Under proposed D-038 suppress the first, resurface the second. Undo a payee-wide recategorisation without losing later overrides. |
| Suppress an alert, change a source or expire a quote between publication and dispatch | No outdated action reaches the adapter, including on resume. |
| Restore after a post-snapshot deletion or successful effect, with a missing journal tail | Quarantine even when the truncated chain is internally valid. Verify new authentication, grant invalidation, effect reconciliation and deletion replay before reopening. |
| Revoke each projection or search for a protected label across scopes | Names, suggestions, counts, pagination and cached results reveal no forbidden records. Exercise all nine [integration contracts](../technical/API_CONTRACTS.md#permitted-cross-module-projections). |
| CORE-01 · Bind owner A, commit and reuse without scope, then bind B and roll back | No stale scope, empty UUID error or other-owner result. A spoofed selector fails. Scoped child references reject foreign parents and a worker cannot edit owner limits. |
| CORE-05 · Run two claimers under forced RLS, then test expiry before and after reclaim, including a transaction that starts before expiry and attempts to renew or publish after it | Only one simultaneous claim. No private input, result or terminal-row read. Both late publication attempts affect zero rows. The live token publishes once. A schedule replay does not duplicate the job. |
| NFR-02 · Check listeners, Host, disk and recovery in Phase 1 | Only 127.0.0.1 listens. Reject a foreign Host even with a valid cookie. Missing encryption evidence, unavailable recovery copies or a wrong backup identity blocks release. Verify the [threat matrix](../technical/SECURITY.md#trust-boundaries-and-threats). |
| INV-01 · Reissue a corrected daily report at the same session and toggle alerts | Keep both revisions with one current head. Owner address changes clear verification. Quiet hours start disabled. A same-day retry creates no second active delivery. |
| CIN-01 · Cinema quote for two at ₹250 each, ₹40 booking fee and ₹60 travel | Known total ₹600. Missing travel yields ₹540 known subtotal and unknown full cost. A cancelled show is excluded. Venue dismissal leaves film taste unchanged. |
| MUS-01 · Music import contains a duplicate recording and a different live cut | Keep distinct cuts. Replaying an addition yields one membership. Simulate a lost reply, revoked grant and unsupported provider. No unverified retry or write. |
| SHP-01 · Shopping offers include an expired coupon, missing delivery fee and another variant | No false cheapest claim or invented saving. Later verify a like-for-like ₹1,200 baseline against ₹1,050 paid gives ₹150, with satisfaction still unknown until rated. |
| TEC-01 · Technology advisory is repeated, narrowed and withdrawn | Match the correct affected version, deduplicate identical revisions, supersede the warning after withdrawal and observe no package or deployment changes. |
| CAR-01 · Career listing appears twice, is dismissed, then closes before submission | One opening, no application from dismissal. A stale approval or changed CV cannot submit. A lost response remains Unknown without a second attempt. |
| WEB-01 · Public portfolio preview includes private metadata or a changed hash | Reject publication. With clean fixtures verify an isolated deployment, keyboard navigation, contact consent and deletion if applicable. Restore the prior approved artifact and verify its hash. |

## Additional phase checks

| Case | Expected result |
|---|---|
| Switch from Windows schedule production to Celery Beat and replay an occurrence | Only one producer is active. PostgreSQL records one occurrence even after replay. |
| Lose the live Redis notification, then reconnect or revoke access | The screen refetches authorised state. Revoked sessions receive no further updates. Polling works during a Redis outage. |
| Send public catalogue and private report requests through a read replica deployment | Catalogue reads can use the replica. Private reads use the primary and fail closed when it is unavailable. |

## Owner acceptance scripts

At the end of each phase, the owner runs its five tasks through the normal entry points and records the candidate commit, fixture version, observed results and Pass, Fail, Blocked or Not run for each task. Use synthetic data until real data is approved. Record the owner's dated sign-off before marking the phase complete. A failed or missing required result keeps the phase open. Keep results local and redact identifying data from shared evidence.

| Phase | Tasks and expected results |
|---|---|
| 1. Local foundation | Run the five [PowerShell commands](#phase-1-owner-commands) for login, owner isolation, import replay, job recovery and backup restore. |
| 2. First vertical slice | Preview a price file with an invalid session → the row and reason appear.<br>Import a valid price file → expected prices and dates are shown.<br>Record a partial fill → holdings and pending shares reconcile.<br>Open the daily report → inputs and MACD/RSI match the fixture.<br>Miss a scheduled run and resume with stale data → one dated report appears and price-dependent advice stays withheld. |
| 3. Expenses and allocation | Import overlapping statements → overlaps count once.<br>Review a transfer and a refund → both follow the expected cash rules.<br>Confirm the cash summary → the total matches the fixture to the paise.<br>Use an incomplete statement period → no positive investable-cash figure appears.<br>Correct an amount while allocation is queued → the stale allocation is invalidated and rebuilt once. |
| 4. Equities and IPOs | Review a stock with pending orders → proposed whole shares respect the ₹3,000 principal cap.<br>Open a falling holding → Hold or Wait and the recovery plan are shown.<br>Review a qualified dividend fixture → the effective exit floor and the 180-day assessment agree.<br>Inspect a concentrated, high-risk sector → fresh buys show Wait.<br>Review an eligible IPO → at most one lot is suggested and execution remains manual. |
| 5. Entertainment and memory | Import a folder and a pasted list → recognised titles and duplicates appear in preview.<br>Correct a wrong edition → the correction survives a restart.<br>Open a movie with missing runtime or artwork → it stays visible with its verification link.<br>Keep, discard or rate a title → saved feedback affects the next applicable recommendations.<br>Review music picks and exercise collection approval using a synthetic adapter → the approved effect runs once. If the provider is unapproved, verify that real writes stay unavailable and the local shortlist works. |
| 6. Shopping, technology and career | Compare two shopping offers → landed cost and evidence match the fixture.<br>Review a technology advisory → its version and applicability are clear.<br>Save an eligible job → it appears once and a stale listing stays ineligible.<br>Revoke a job action approval with a synthetic adapter → submission is blocked. If the provider is unapproved, verify that real submissions stay unavailable and the local draft works.<br>Open the cross-module summary → sources and missing evidence are visible without private-data leakage. |
| 7. Private app readiness | Complete login and an import at phone width → the flow fits and errors remain visible.<br>Navigate the key flow by keyboard → focus and feedback are usable.<br>Trigger an eligible alert → the verified owner receives it once.<br>Stop the agent while work is queued → no new external action is authorised.<br>Restore a backup and measure the nominated workflow → restoration and laptop operating gates pass. |
| 8. Public portfolio | Review the approved build on a phone → layout and calls to action work.<br>Navigate the public site by keyboard → focus and forms work.<br>Open an invalid URL and preview a shared link → the custom 404 and metadata appear.<br>Use the approved contact flow → validation, consent and confirmation match its design.<br>Inspect the public build and requests → only approved public content is present and no private endpoints are contacted. |

### Phase 1 owner commands

Phase 1 delivers the test targets below in `tests/acceptance/test_phase1_owner.py`. Run each command from the project root after the Phase 1 candidate and its test dependencies are installed. The targets must exercise the real local API, runner and backup path using a disposable PostgreSQL database, two synthetic owners and a local delivery sink. Each command should print an observed result the owner can compare with the expectation. A missing or skipped target leaves the check incomplete.

| Task | PowerShell command | Expected result |
|---|---|---|
| Sign in and read your own record | `& .\venv\Scripts\python.exe -m pytest -v -s tests/acceptance/test_phase1_owner.py::test_own_record` | Synthetic owner A signs in through the API and can read A's record. |
| Try opening another owner's record | `& .\venv\Scripts\python.exe -m pytest -v -s tests/acceptance/test_phase1_owner.py::test_other_owner_record` | Reuse A's session with B's record URL. The API denies access, no record data is returned, and PostgreSQL denies the read under A's role scope. |
| Replay a file import | `& .\venv\Scripts\python.exe -m pytest -v -s tests/acceptance/test_phase1_owner.py::test_import_replay` | Submit the same synthetic file twice through the import workflow. The committed row and resulting effect each appear once. |
| Interrupt and resume a job | `& .\venv\Scripts\python.exe -m pytest -v -s tests/acceptance/test_phase1_owner.py::test_job_recovery` | Interrupt a synthetic job before completion, resume it, and observe one completed result. |
| Restore an encrypted backup | `& .\venv\Scripts\python.exe -m pytest -v -s tests/acceptance/test_phase1_owner.py::test_backup_restore` | Restore into quarantine within the Phase 1 time limit. Counts and access boundaries match, and revoked authority stays revoked. |

## How a change is accepted

The controller selects required checks before building. The builder records what changed, runs local checks and completes the [three audit passes before pushing](AGENT_WORKFLOW.md#before-every-github-push). An independent reviewer checks the actual diff or design against the requirement, follows affected paths, and challenges important assumptions. The reviewer can use Ponytail and, when code exists, code-review-graph for structural context. Tool output is corroborated by reading source and running the correct checks.

For a release, retain the version, command or workflow, fixture version, environment, actual result, and relevant state samples. Record failed or unexecuted checks and explain their impact before a release decision. Approve release only when required evidence and owner sign-off are available. Keep temporary reports and private artifacts under .work/ and publish only sanitised results.

The documentation phase can run link, scope and coverage verification and the venv smoke check. Application test results begin when the corresponding code and environment exist.
