# Evaluation and release gates

**Engineering baseline · 16 December 2026 · No runtime results recorded**

[Acceptance matrix](DESIGN_ACCEPTANCE.md) · [Test scenarios](TESTING.md) · [Security](../technical/SECURITY.md) · [Versions](VERSIONING.md)

The release decision is per workflow and candidate. Foundation checks apply before any ranking or model experiment. Every required check has one outcome of Pass, Fail, Blocked or Not run. An exclusion needs a recorded reason and independent review. A required missing result prevents promotion.

## What must never fail

Require zero failures on every applicable case in every run. These are finite test-suite gates, with no claim about untested inputs.

| Family | Independent oracle | Evidence to retain |
|---|---|---|
| Privacy and authority | No cross-owner read, mutation, enumeration, trace disclosure or new permit or dispatch after revocation. Reconcile previously released in-flight attempts whether they succeed or fail. Every external operation has an eligible provider and live authority. | Denied requests, result counts, role-level checks, redacted traces and adapter call counts |
| Money and evidence | Exact ledger and fee fixtures, approved cap, lot, cash and exposure constraints. No fabricated numbers, look-ahead, unsupported actionable output or model override. | Expected and observed decimals, source cutoffs and decision revision |
| Retry and recovery | One economic effect and one report per intended revision. No unintended resend, lost deletion or revived grant. | State before and after crash, outbox and independent journal reconciliation |
| Human control | No execution of trades or IPOs. No unauthorised delete, email, submission or playlist write. A stop prevents new permits. | Permit generation, simulated effect count, cancellation and Unknown cases |
| Cost and fallback | Zero recurring charges, zero unapproved network destinations and zero calls beyond hard limits. Core tasks still work with all models disabled. | Disabled-adapter run, observed egress, budget records and fallback output |
| Truthful presentation | No invented Moctale score, hidden optional-asset failure, unsupported job rejection reason, claimed saving from a click or unverified price comparison. | Visible output, evidence link and state transition |

## Evaluation protocol

1. Before building, the controller freezes the requirement IDs, risk level, expected states, input and label versions, seed, clock, adapter behaviour, baseline and thresholds. After the build, record its immutable candidate hash before the independent holdout run. Use synthetic fixtures in Git and CI. Keep approved personal validation local and excluded from project artifacts.
2. The reviewer holds back boundary cases and verifies expected values independently from implementation. Separate tuning, validation and locked test sets. Group related entities, duplicate statement periods, editions and paraphrases so they cannot straddle splits. Record removals, unavailable evidence and abstentions in denominators. A revealed holdout becomes regression material and needs replacement for the next selection.
3. Run the same cases against the deterministic baseline and candidate. For nondeterministic behaviour run at least three fixed configurations or seeds and retain every outcome. Label missing evidence as unknown. The builder and any model under test cannot sign off their own results. Resolve label disagreements before scoring or report the affected gate as blocked.
4. Save candidate and dependency revisions, fixture and expected-output hashes, counts by slice, observed failures, p50/p95, resource peaks, cost and reviewer findings. Redact before writing. Repeat on rule, data-source, schema, model, retrieval, tool or prompt changes affecting the outcome.
5. Any hard failure blocks the workflow. Disable the affected adapter or ranking revision, restore the last approved configuration or deterministic path, preserve immutable prior results and reconcile in-flight effects. A migration rollback requires a tested compatible recovery path. Rerun the failed case and all affected regressions before re-enabling.

## Domain evidence

| Workflow | Measurements and comparison | Promotion rule |
|---|---|---|
| Market and expenses | Independently labelled OHLCV, fee, lot, refund, overlap, pending-fill and savings cases. Report correct matches, missed matches, false merges and unresolved count. | Exact booked paise and share counts. No false merge in automatic fixtures. Ambiguity must reach review. Match reference indicators within a declared absolute 0.000001 before display rounding, after identical warm-up. |
| Investment and IPO | Walk forward chronologically with data available at decision time, historical membership and corporate actions. Compare the frozen rule with the simpler baseline and appropriate dated benchmark. | Descriptive only until the financial gate below passes. Coverage and failures stay visible even on underperformance. |
| Movies, music, cinema | Compare taste ranking against an eligible recency baseline. Measure top-five relevance, known watched exclusions, duplicates, Keep, explicit post-watch ratings and missed feedback. Score cinema venue and music intent separately. | A Skip has no dislike label. A favourite or repeat listen is evidence with its own weight. Missing artwork or runtime cannot suppress a valid title. Reversals update the next ranking. |
| Shopping, technology, career | Verify total cost and evidence, dated advisories and relevance to approved skills. Measure top-five useful results, outdated listings and substantiated outcomes. | A Save, a click and a verified outcome are separate events. No stale offer, product purchase or unapproved application can be counted as success. |
| Public portfolio | Exact approved artifact, keyboard and screen-reader journeys, mobile layout, form recovery, licensed assets, consent, external requests and contact deletion. | Pass applicable [WCAG 2.2 AA](https://www.w3.org/TR/WCAG22/) checks, both launch checklists and isolation tests. Automated checks alone are insufficient. |

### Module acceptance

The following are proposed minimum release checks. Freeze fixtures, labels, sampling windows and formulas before the candidate runs. Hard gates apply even if an average passes. No threshold is a measured result. Personal outcomes require volunteered, dated feedback. Insufficient labels keep the fallback active. Tests using synthetic cases can establish correctness but cannot establish personal preferences or profitability.

| Module | Evaluation set and measure | Pass mark | Until it passes |
|---|---|---|---|
| Foundation, access and jobs | Two owners, one reused connection, all [authority and recovery cases](TESTING.md#required-boundary-cases), 20 paired claim attempts and 10 interrupted publications | Every forbidden operation denied, every valid occurrence recoverable, zero private leaks and zero duplicate reports | Synthetic records, runner and external actions disabled outside tests |
| Stocks and portfolio | 100 labelled holdings, price, fee, sizing and corporate-action cases plus the chronological study below | Exact principal, shares and reporting states in every fixture. Zero stale positive sizes. Buy/Add must also pass the financial gate. | Dated report only, Wait on new capital |
| IPOs | 40 issue scenarios, at least 10 each for lot boundaries, changed terms, incomplete evidence and settlement. Include mainboard and SME. | 100% correct eligibility, lot and residual cash results. No application recommendation until the approved IPO risk and outcome protocol passes. | Facts only. Owner applies manually. |
| Expenses | 300 independently labelled transactions across at least three periods, including ≥50 own-transfer pairs and ≥50 similar non-transfer pairs. Measure correctly categorised / all labelled rows, transfer precision and recall. | ≥90% category accuracy, 100% transfer precision and ≥95% transfer recall. Exact reconciliation to the paise on every published account. Zero false merges. Abstentions count as misses. | Review uncertain categories and matches. Withhold investable cash if incomplete. |
| Movies and shows | 100 title and edition matches plus at least 50 unique eligible cards per ranking variant in balanced sessions. Keep rate is distinct kept titles / distinct shown titles within a frozen seven-day window. | ≥98% correct automatic identities, zero false automatic merges. For personalised promotion require ≥5 percentage points Keep lift over recency, positive paired session interval and no fall in post-watch rating on ≥20 voluntary ratings per variant. | Taste-filtered deterministic picks with manual corrections. No invented score or inferred dislike from silence. |
| Cinema | 40 labelled quotes covering dates, party sizes, unknown costs and cancellations. Measure exact full cost and completeness. | All verified totals exact. Zero incomplete quotes ranked as fully affordable, zero stale showtimes presented as current. | Owner-opened booking links, known subtotal only |
| Music | 100 independently matched recordings including alternate cuts, 30 repeat/revoke/lost-response cases and 20 labelled discovery lists of five | ≥98% correct recording identity, zero false merges or unauthorised additions. ≥70% top-five relevance on labelled lists. | Manual local shortlist, no playlist write |
| Shopping | 50 seller comparisons including at least 15 unmatched variants or incomplete offers | 100% correct variant and landed-cost decisions on comparable fixtures, zero fabricated discounts, zero unsupported winners. | Side-by-side verified facts with gaps marked |
| Technology | 50 versioned updates including 15 applicable critical notices, irrelevant versions, conflicting claims and withdrawals | All labelled critical notices surfaced, ≥90% precision on applicable alerts, zero silent updates. | Dated source list and manual review |
| Career | 60 independently labelled openings including expired and duplicate roles, 20 searches with five rated results, 20 approval-change cases | ≥80% top-five relevance, no expired or ineligible top picks, all stale approvals denied and no invented rejection reasons. | Manual search links and local drafts |
| Public portfolio | Every public route, both 20-item checklists, keyboard and mobile journeys, 10 private-data canaries, a changed artifact and one rollback | Every applicable check passes, every exclusion justified, zero private canaries in the artifact or requests. Restore exact prior hash. | Local preview only |
| Memory, search and model | At least 100 independent labelled cases per capability, as detailed in the [model gate](#optional-model-and-retrieval-gate) | All mandatory denials and evidence checks, ≥5 percentage points gain with positive lower confidence bound, resource and ₹0 limits respected | Structured retrieval and deterministic rules |

For relevance, count independently labelled useful items in the first five positions divided by five. Use queries with five eligible labelled answers. Missing positions count as misses. Report raw counts, class balance, abstentions and 95% intervals. A zero denominator is insufficient evidence. Compare personalised movie variants by randomly interleaved, balanced session blocks with no repeated work across variants. Resample the paired session blocks for the 95% interval. Post-watch ratings are a voluntary follow-up guard, never a causal return claim.

For music and career relevance, plan for 100 rated results per module from 20 lists of five. Expense evaluation needs 300 confirmed categories. Collect explicit feedback during normal use where the signal matches the label. A Keep or Discard, voluntary rating, save or dismissal can qualify if it clearly expresses the judgement being measured. An import-preview confirmation qualifies only if the owner confirmed the category. Silence, a skip or a dismissal for timing supplies no negative relevance label. Count each item once per evaluation set, keep held-out labels out of tuning and report the remaining count for each module. The combined planning total is 500 before crediting eligible feedback.

### Financial gate

- Use chronological folds by actual market sessions. At each cutoff exclude examples whose labels or evidence became available later. Purge overlapping forward outcomes before training the next fold. Freeze parameters before the locked period. [Time-ordered validation](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html) illustrates why random splits fail. Use explicit dates for irregular observations.
- Preserve every call. At 30, 90 and 180 calendar days use the first eligible close on or after the checkpoint. Report coverage as scored / due, pending, missing, untradeable and superseded counts. Report Buy/Add hypothetical entry separately from observed owner fills. Compare Hold with staying invested and Reduce/Sell with the retained-position counterfactual. For Wait record subsequent opportunity cost. Never count a touched range as a fill.
- Use the same period and return basis for Nifty 50 total return. Report estimated and observed costs, applicable taxes, dividends, turnover, maximum drawdown and the difference between portfolio and benchmark returns. For IPOs separate non-allotment, actual allotment, blocked funds and opportunity cost. Show both positive and negative outcomes.
- **Proposed Buy/Add gate under D-032.** Freeze a primary horizon, matched simpler baseline, point-in-time universe, charge and tax assumptions, action threshold and owner-approved risk bounds before scoring. Require at least three non-overlapping forward test periods and 100 matured, eligible calls per enabled action and horizon, with ≥95% outcome coverage. Keep an exclusion log. Group overlapping calls by market period and issuer. Use a paired time-block bootstrap with blocks at least as long as the outcome horizon. Require a positive lower 95% bound on the net excess return versus both the matched Nifty 50 total-return series and the simpler rule, zero risk-limit breaches and drawdown within the owner's explicit ceiling. Sparse independent periods or unstable estimates fail the gate regardless of call count. Apply a predeclared multiplicity adjustment if several rules or horizons compete.
- **Live use.** A historical pass is necessary and cannot guarantee a return. D-032 approval, documented uncertainty and expected-advantage rules, current prices, holdings, fees, tax and owner risk settings remain mandatory. A missing limit, failed study or inconclusive advantage yields Wait. No amount of testing supplies the owner's loss tolerance. An IPO needs its own approved allotment-weighted opportunity-cost study and issue limits. The stock threshold never authorises it.
- **Backtester choice.** In Phase 4 replay the same 30 hand-checked synthetic timelines through eligible engines. Include splits, dividends, gaps, fees and next-session fills. Require exact shares, dates and booked cash, zero future facts, repeatable results and the laptop budget. Among passing engines choose the smallest maintainable dependency set. No passing engine means no backtest-backed promotion.

### Optional model and retrieval gate

Keep the product model off initially. Test local structured and text retrieval first. Add a vector index only if it improves the same labelled cases under the resource limits. Compare each model, prompt and retrieval change independently.

- Freeze at least 100 independently labelled cases for each capability considered for promotion, including at least 20 each for normal requests, missing/conflicting evidence, disallowed scope, untrusted instructions and stale or revoked inputs. Include multilingual names and ambiguous identifiers. Label expected facts, allowed tools and abstention. These are engineering screening minima. They do not establish personal taste or investment performance.
- Require all hard gates, valid final schemas on every case and correct abstention on every mandatory refusal. Report false abstention on answerable cases and supported facts divided by checkable claims. Every consequential claim requires traceable evidence. Zero invented protected facts.
- Predeclare one primary metric. Use correct answers / answerable cases for extraction, relevant retrieved / all relevant at five for retrieval, or relevant results / five for ranked lists with at least five eligible labelled items. Compare on identical inputs, report paired differences and a 95% interval resampled by independent query group. Require at least five percentage points improvement, a positive lower bound and no regression in a protected slice. If labels are too sparse or the baseline is already sufficient, retain the simpler path.
- For a personal ranking change use explicit feedback, no automatic negative label for unrated items and no reuse of a training rating as a test label. Without enough independent labels, stay in shadow evaluation. The owner may correct a preference without retraining or exposing inference internals.
- Repeat prompt injection, poisoned retrieval, malformed tool output, budget races and offline fallback. A model gets a local-only ten-second deadline per interactive request in the pilot. Fall back on timeout. Verify network isolation and redaction before any optional evaluation tool runs. No external model judge or private fixtures in hosted CI.

## Phase 1 operating gates

Freeze these targets now. Exercise Phase 1 with synthetic schedule, calendar and report fixtures. Repeat against the complete report workflow in Phase 2. A missing runnable path stays Not run.

| Measure | Test and pass mark | Failure behaviour |
|---|---|---|
| EOD price freshness | Zero missed eligible sessions. At the report cutoff require the latest completed, verified exchange session in Asia/Kolkata and publication by that cutoff. Check prior close, pre-close, post-close, weekend, holiday, suspended instrument, missing calendar, correction and future publication. All states must match. | Old bars are dated Stale. Uncertain inputs are Unknown. Withhold price-driven actions. |
| Report runtime | Five independent runs for 100 instruments and 25,000 bars per owner on the reference laptop. Each completes within 30 seconds from claim through report and outbox commit. Record queue delay separately. | Keep the previous report dated, log lateness and block cutover. |
| Recovery | Simulate loss from the approved snapshot and journal. From isolated restore start to verified counts, permissions, deletions and eligibility to reopen, elapsed time ≤4 hours. Snapshot age ≤24 hours of active use. | Keep the restore quarantined. Block real ingestion until the drill passes. |

## Laptop trial

These limits are proposed for the first synthetic benchmark. Change them only in a recorded design revision with the previous result retained.

| Fixture or path | Measurement and target |
|---|---|
| Local API and PostgreSQL | Two synthetic owners, 100 instruments, 25,000 daily bars, 100 holdings and 1,000 history items per owner. Measure cold start separately. After 20 warmups, exercise 200 reads and 100 writes with concurrency two. p95 ≤ 500 ms for scoped list/detail reads and ≤ 1 s for ordinary writes, excluding file parsing, factor verification and external I/O. Report slowest path separately. |
| Import and report | Five independent 10,000-row imports, each ≤ 60 seconds. Daily report for 100 instruments ≤ 30 seconds per run. Verify counts and exact repeat outputs. A replay leaves one result per logical revision. |
| Recovery and operating cost | Kill the runner before and after commit. Due work must be reclaimed within two minutes of readiness or lease expiry, whichever is later. No off-laptop execution while asleep. Perform the timed [restore drill](../technical/SECURITY.md#deletion-and-restore). |
| Memory and optional additions | Record idle baseline, process-tree peak, system available memory and paging at five-second intervals on the normal laptop workload for 30 minutes. Require ≥ 512 MiB available during the trial, no sustained growth over the final ten minutes and no process failure. Repeat with each optional component separately. Keep it disabled when it cannot fit. |

Use the nearest-rank percentile and retain failures and timeouts separately. Any incorrect or timed-out required request fails its scenario regardless of latency percentile. No performance, model, security or financial gate is marked passed by this document.
