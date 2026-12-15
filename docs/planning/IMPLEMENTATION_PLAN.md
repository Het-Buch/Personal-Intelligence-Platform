# Implementation plan

**Proposed order · 14 December 2026**

Work proceeds after requirements and design acceptance. The [task register](TASKS.md) tracks work status. The [PRD](../product/PRD.md), [decision register](../architecture/DECISIONS.md), and [technical requirements](../technical/TECHNICAL_REQUIREMENTS.md) govern scope. Every stage uses the zero-recurring-cost baseline in [AGENTS.md](../../AGENTS.md), [testing standard](TESTING.md), and [versioning policy](VERSIONING.md).

| Phase | Scope | Exit evidence |
|---|---|---|
| 0. Design | Finalise access boundaries, evidence contracts, retention, job lifecycle, data source criteria and zero-cost paths. Keep all agreed domain requirements traceable. | Review docs against the transcript. Validate the open licenses, zero-cost local path and unresolved dependencies for phase 1. Confirm the first slice with owner. |
| 1. Local foundation | Versioned developer environment, migrations, identity/ownership, structured evidence, local runner and fixtures. Choose minimal runtime dependencies and document their purpose. | Start on Windows using the project setup. Run transaction, permission and crash-recovery checks with synthetic users. Restore a local backup and verify counts/ownership. |
| 2. First vertical slice | End-of-day Indian stocks, manual holdings and watchlists, permitted end-of-day price import, exposure, baseline features including MACD and RSI, and a descriptive local daily report. Phase 4 validates actionable ranges, windows and exits before publishing them. | Import representative fixtures twice, verify reference indicator values, run a scheduled report, simulate interruption and replay, and inspect holdings and report. Test stale or missing price suppression and record evidence. |
| 3. Expenses and allocation | Statement preview and reconciliation, savings, obligations, reserves and a dated cash interface to investments. | Verify overlaps, transfers and refunds. Apply a correction while an allocation is queued and confirm a valid recomputation with each reservation counted once. |
| 4. Equity and IPO depth | Indian equity corporate actions, the per-stock buy cap, valuation and decision history, validated entry ranges, holding windows and exit rules, source-proven charges and tax logic, mainboard/SME IPOs, benchmarks and backtests. | Test INR and whole-share sizing, stock cap and IPO lot boundaries, dated inputs, unsupported rules, corporate actions, blocked cash and point-in-time evaluation. Require documented validation evidence before publishing actionable recommendations. Confirm the app offers no execution path for trades or IPOs. |
| 5. Entertainment and memory | Deliver the first usable local Entertainment screen with folder and pasted collection import, name discovery, match corrections, marks, ratings and source-linked recommendations. Add cinema and music after the movie and show workflow, along with approved collection writes. | Verify taste-first ordering, direct Moctale links, owner confirmation above 80%, and visible cards when runtime or wallpaper is missing. Check optional source provenance where present. Exercise folder selection, import preview and correction, discovery after restart, Keep, Discard with or without a reason, and marks and ratings through the screen. Inspect stored records and verify the next run reads saved feedback. Preserve known-viewing, playlist dedupe and revoked-approval checks. |
| 6. Shopping, technology and career | Source adapters, ranked findings, saved lists, approval gates and cross-module summaries. | Compare source evidence and affordability, test ranking and correction examples, and verify approval requirements for each supported external action. |
| 7. Private app readiness | Harden the private app across modules. Finish responsive layouts, authentication, forms, charts, import and settings flows, notifications, recovery, accessibility and documentation. Apply the relevant [launch requirements](../product/PRD.md#launch-requirements). Validate local operation under actual usage. | Run independent review plus end-to-end, permission, accessibility, backup/restore and performance checks. Exercise the actual app and inspect data and logs. |
| 8. Public professional portfolio | Separate static or low-complexity public site with owner-approved content and contact behaviour. Reuse only approved professional data. | Run the public [launch requirements](../product/PRD.md#launch-requirements) against the deployed site and verify applicable consent and policy requirements. Verify isolation from the private app. |

Keep local and permitted manual paths. Any additional runtime or release tool must pass the [open-source and cost audit](../technical/TOOLING.md#supplied-repository-decisions) and the applicable functional checks. Capture release evidence locally.

## Requirement-to-verification coverage

| Requirement IDs | Evidence owner and phase |
|---|---|
| CORE-01, CORE-02, NFR-02 | Foundation and feature tests in phases 1–7. Verify domain permissions, idempotent staged imports, export and backup restoration. |
| CORE-03, CORE-05 | Phase 2 and each module expansion. Inspect decisions, freshness, missed runs, alert dedupe, and retries. |
| CORE-04 | Phases 2, 4–7. Exercise approvals for exact changes, revocation, kill switch, audit, and manual finance execution. |
| CORE-06 | Phase 5 and subsequent module additions. Test context scope, corrections and preference learning. |
| NFR-01, NFR-03, NFR-04 | Every phase. Track cost, test degraded states and require independent review with reproducible checks. |
| INV-01, INV-02, INV-03, IPO-01 | Initial phase 2, broader phase 4. Verify imported amounts, market eligibility, decision guards, benchmarks, corporate actions and IPO reservations. |
| EXP-01 | Phase 3. Reconciliation, savings and investable cash with obligations. |
| MOV-01, CIN-01, MUS-01 | Phase 5. Verify collection import, discovery, match corrections, ratings, movie card evidence, saved picks and preference updates. Test viewing status, theatre comparisons and authorised playlist flow. |
| SHP-01, TEC-01, CAR-01 | Phase 6. Source evidence, fit, expiry and action boundaries. |
| WEB-01 | Phase 8. Publication approval, accessibility, public metadata and finance/data isolation. |

## Build and release workflow

1. **Controller.** Define acceptance criteria, context, file or workflow boundaries, and tests to run. Use the [project context](../architecture/CONTEXT.md) before selecting infrastructure.
2. **Builder.** Use Ponytail’s simple-first approach. Reuse the repository’s patterns and prefer the least new machinery that satisfies the entire task. Preserve authorisation, recovery, accessibility and correctness.
3. **Independent reviewer.** Inspect the requirement and real diff, challenge assumptions, trace affected callers and assess security, state, failure paths and evidence. Evaluate code-review-graph as a tool for code context when application code is present. The reviewer can use the graph and still inspect the affected source and tests.
4. **Execute and verify.** Run the specific checks, exercise the feature, test relevant failure paths, and inspect persisted state and audit events. Record the command, fixture, actual outcome, and unsatisfied checks.
5. **Ship.** The owner accepts the result after independent review and execution. Document the cooldown, approved build scripts, secret checks and release ownership. Verify those controls before release.

Keep build/test evidence in .work/ during a run. Keep approved design, decision and delivery records in the documentation folders.
