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

## Add these when the feature exists

- **Browser and accessibility.** Use Playwright or a verified browser tool for login, imports, charts, keyboard navigation, smaller layouts, form error recovery and approvals. Inspect backend state after a browser action. This proves the UI invokes the real flow.
- **Provider contracts.** Use format fixtures and a tightly scoped live smoke test for an approved adapter. Check schema drift, missing fields, timestamps, quotas, rounding and permission assumptions. This catches failures local code cannot control.
- **Finance backtests.** Use versioned point-in-time data and fee and lot fixtures for the phase in scope. Validate MACD, RSI and the other accepted features against independent reference values and exercise warm-up, flat prices, missing bars and corporate actions. Use chronological walk-forward splits. Exclude training examples whose outcome window overlaps the evaluation period. Use only inputs known by the decision time, including historical instrument eligibility and delistings where relevant. Set minimum out-of-sample observations, net performance and risk criteria before evaluating the holdout. Simulate execution from the next eligible session with costs, spreads or slippage as applicable. Report results against the simpler rule and benchmark and reconcile metrics with independent totals.
- **Recommendation and policy evals.** Add fixed examples before a model can affect recommendations or tools. Cover correct abstention, stale evidence, permission boundaries, untrusted external text, context isolation and output shape. Consider promptfoo once eval cases are useful. The final money and permission decisions remain deterministic. Use the [evaluation gates](EVALUATION.md) for baselines, holdouts, metrics and rollback.
- **Security checks.** Start with dependency and secret checks plus application and database permission tests. Evaluate a bounded defensive web scan of the owned app before exposing it over a network. MobSF has a role if a native or packaged mobile artifact exists.
- **Performance and recovery.** Measure timing, memory, schedule lag, queue age, and data size on the actual laptop with expected data. Verify backup restore and migration recovery before trusting a private dataset to the system. Add sustained-load tests when real service or worker thresholds are at risk. Freeze [pilot thresholds](EVALUATION.md#laptop-trial) before the first measured run.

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
| New Buy has uncertain benchmark edge, a satisfactory holding fails a fresh-buy screen, or free cash exceeds a risk cap | Return Wait for new capital when the edge is uncertain. Require an independent exit reason for Reduce or Sell. Cap buy size by both available cash and risk. |
| A stock costs ₹2,500, ₹100, ₹3,000 or ₹3,001 with zero prior exposure and enough cash after charges | The cap allows 1, 30, 1 or 0 shares. The last case returns Wait. |
| A stock entry ranges from ₹98 to ₹102, or the current holding cost and pending buys already total ₹2,500 | Use ₹102 per share for the entire range. With zero prior exposure the cap permits 29 shares. With ₹2,500 already committed, the cap permits 4 shares at ₹102. Reconcile listings and accounts before applying the cap. |
| ₹2,000 is already in a ₹500 stock and enough cash is free | Buy 2. Money in one stock never passes ₹3,000 before charges. |
| A holding cost ₹2,000 and is now worth ₹3,500. The proposed entry is ₹100 and free cash is ₹1,000 with ₹5 in estimated charges | Cost basis leaves ₹1,000 of cap headroom. Cash after charges limits the buy to 9 shares. |
| An IPO lot costs ₹14,800 with ₹20,000 safely investable, or the allotted holding already exceeds the stock cap | Evaluate the IPO using lot size and cash. After listing, allow no further buy while the holding is at or above the cap. The cap alone does not trigger a sale. With only ₹10,000 safe to invest, the application is withheld. |
| A holding already has ₹8,000 in it | Return no Buy or Add. The limit alone creates no Reduce or Sell. |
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

## How a change is accepted

The controller selects required checks before building. The builder records what changed and runs local checks. An independent reviewer checks the actual diff or design against the requirement, follows affected paths, and challenges important assumptions. The reviewer can use Ponytail and, when code exists, code-review-graph for structural context. Tool output is corroborated by reading source and running the correct checks.

For a release, retain the version, command or workflow, fixture version, environment, actual result, and relevant state samples. Record failed or unexecuted checks and explain their impact before a release decision. Approve release only when required evidence is available. Re-run affected checks after a fix. Keep temporary reports and private artifacts under .work/ and publish only sanitised results.

The documentation phase can run link, scope and coverage verification and the venv smoke check. Application test results begin when the corresponding code and environment exist.
