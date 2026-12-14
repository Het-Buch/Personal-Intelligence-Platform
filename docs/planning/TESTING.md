# Testing and release evidence

**Design baseline · 14 December 2026**

[PRD](../product/PRD.md) · [Implementation plan](IMPLEMENTATION_PLAN.md) · [Versioning](VERSIONING.md) · [Task register](TASKS.md)

Testing earns confidence at a particular boundary. Start with tests that would catch a wrong financial result, unauthorised data access, duplicate action, failed recovery or misleading output. Add specialized tooling once its boundary exists. All required checks must be runnable within the ₹0 recurring budget.

## First milestone checks and why they exist

| Layer | Use | Why |
|---|---|---|
| Unit tests | pytest for deterministic calculations, freshness guards, eligibility, normalisation, retry policy and access-policy decisions | Catch precise rule errors in small cases. Include zero and negative values where valid, fractional shares in later US support, decimal rounding, stale timestamps and exact thresholds. |
| PostgreSQL integration | pytest against a disposable local database using actual roles, policies, constraints, transaction boundaries and migrations | A mocked repository cannot prove database enforcement, concurrent claim behaviour, unique import keys, owner isolation, rollback or repeatability. Seed two synthetic owners even for a single-owner pilot. |
| Local end-to-end | Exercise the normal import → confirmation → report → verification workflow against the actual local application and database, using a versioned synthetic fixture | Proves the pieces connect and the owner sees the correct result. Assert both the response and persisted state. |
| Failure and recovery | Stop or interrupt a controlled job run, replay a request, resume a missed local schedule, simulate stale data or provider failure, then inspect the resulting state | Proves recovery and catches false success, double-reporting, orphan jobs and stale recommendations. |
| Architecture and documentation checks | Check local links, requirement coverage, diagrams and accepted constraints. Independent review challenges requirements and design decisions against concrete counterexamples | Keeps the written design internally consistent and helps catch forbidden dependency paths before implementation. Document checks and design review have different evidence. |

Start with synthetic data. Use a small set of fixtures for two owners, dated prices, repeatable holdings imports, duplicate requests, a demonstrably stale input, and recovery after interruption. Test with injected clocks and stubbed provider responses so core results are repeatable. Separately smoke-test permitted provider integrations when they are selected.

## Add these when the feature exists

- **Browser and accessibility.** Use Playwright or a verified browser tool for login, imports, charts, keyboard navigation, smaller layouts, form error recovery and approvals. Inspect backend state after a browser action. This proves the UI invokes the real flow.
- **Provider contracts.** Use format fixtures and a tightly scoped live smoke test for an approved adapter. Check schema drift, missing fields, timestamps, quotas, rounding and permission assumptions. This catches failures local code cannot control.
- **Finance backtests.** Use versioned point-in-time data and fee/FX/lot fixtures for the phase in scope. Check that future data cannot influence a historical decision and that metrics reconcile with independent totals.
- **Recommendation and policy evals.** Add fixed examples before a model can affect recommendations or tools. Cover correct abstention, stale evidence, permission boundaries, untrusted external text, context isolation and output shape. Consider promptfoo once eval cases are useful. The final money and permission decisions remain deterministic.
- **Security checks.** Start with dependency and secret checks plus application and database permission tests. Evaluate a bounded defensive web scan of the owned app before exposing it over a network. MobSF has a role if a native or packaged mobile artifact exists.
- **Performance and recovery.** Measure timing, memory, schedule lag, queue age, and data size on the actual laptop with expected data. Verify backup restore and migration recovery before trusting a private dataset to the system. Add sustained-load tests when real service or worker thresholds are at risk.

## Required boundary cases

| Case | Expected evidence |
|---|---|
| Import or schedule invoked twice | One committed result and one notification intent. Show both attempts and the same business result. |
| Two workers contend for one job | One valid lease and at most one committed effect. An expired lease cannot publish an old result. |
| Stale price or halted provider | Last validated value stays readable with a timestamp. Price-dependent action is withheld and reason is visible. |
| Another synthetic owner's resource referenced through a normal application route or database role | No record is returned or changed. The test demonstrates both application and RLS enforcement. |
| Approval revoked, expired or request changed | The attempted effect is blocked before the external adapter call. An audit record explains why. |
| Provider reports success but the local response is lost | Reconcile using provider evidence or require manual review before the adapter sends again. |
| Score missing, equal to 80, or just above 80 | Only a verified score above 80 clears the numeric movie gate. Taste and viewing status are still evaluated. |
| Expense summary corrected after allocation was computed | The old allocation is invalidated, and the re-run counts each commitment once. |
| Chosen source or hosted quota is exhausted | The app reports the condition and takes its defined free or local fallback. No charge is initiated. |

## How a change is accepted

The controller selects required checks before building. The builder records what changed and runs local checks. An independent reviewer checks the actual diff or design against the requirement, follows affected paths, and challenges important assumptions. The reviewer can use Ponytail and, when code exists, code-review-graph for structural context. Tool output is corroborated by reading source and running the correct checks.

For a release, retain the version, command or workflow, fixture version, environment, actual result, and relevant state samples. Record failed or unexecuted checks and explain their impact before a release decision. Approve release only when required evidence is available. Re-run affected checks after a fix. Keep temporary reports and private artifacts under .work/ and publish only sanitised results.

The documentation phase can run link, scope and coverage verification and the venv smoke check. Application test results begin when the corresponding code and environment exist.
