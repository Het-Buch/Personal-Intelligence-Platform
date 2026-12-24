# Implementation plan

**Proposed order · 16 December 2026 · [Readiness](DESIGN_ACCEPTANCE.md#readiness-on-16-december-2026)**

Work proceeds after requirements and design acceptance. The [task register](TASKS.md) tracks work status. The [PRD](../product/PRD.md), [decision register](../architecture/DECISIONS.md), and [technical requirements](../technical/TECHNICAL_REQUIREMENTS.md) govern scope. Every stage uses the zero-recurring-cost baseline in [AGENTS.md](../../AGENTS.md), [testing standard](TESTING.md), and [versioning policy](VERSIONING.md).

| Phase | Scope | Exit evidence |
|---|---|---|
| 0. Design | Complete the [system design](../architecture/SYSTEM_DESIGN.md), [database design](../technical/DATABASE_DESIGN.md), [API contracts](../technical/API_CONTRACTS.md) and [security](../technical/SECURITY.md), [evaluation](EVALUATION.md), economic and runtime boundaries for every module. | Follow the [design acceptance record](DESIGN_ACCEPTANCE.md). Reconcile review findings, validate first-slice prerequisites and confirm phase acceptance with the owner. |
| 1. Local foundation | After explicit owner approval, qualify the [runtime](../technical/SYSTEM_STACK.md#selected-foundation-and-alternatives), pip ≥26.1 in `venv/` and [Phase 1 tables](../technical/FOUNDATION_SCHEMA.md). Use synthetic users and a local delivery sink. Build local first-owner setup and password-plus-TOTP sign-in at the operator and API entry points. Screen work belongs to later phases. | Test [auth and import boundary cases](TESTING.md#required-boundary-cases), scope binding, forced RLS, concurrent claims, lease expiry, privacy generations, outbox replay and journal recovery. Check actual loopback listeners and Host rejection. Verify disk encryption and separate disk and backup key custody. Restore an encrypted backup in quarantine within four hours, verifying counts, isolation, deletion and revoked authority. Run the [Phase 1 fixture gates](EVALUATION.md#phase-1-operating-gates) before real imports. |
| 2. First vertical slice | End-of-day Indian stocks, owner settings, partial fills, pending orders, manual holdings and watchlists, permitted end-of-day price import, exposure, baseline features including MACD and RSI, and a descriptive local daily report. Phase 4 validates actionable ranges, windows and exits before publishing them. | Import representative fixtures twice, verify reference indicator values, run a scheduled report, simulate interruption and replay, and inspect holdings and report. Test stale or missing price suppression and record evidence. Confirm report revision deduplication, verified address, daily time, urgent switch and quiet hours off by default. |
| 3. Expenses and allocation | Statement preview and reconciliation, savings, obligations, reserves and a dated cash interface to investments. | Verify overlaps, transfers and refunds. Apply a correction while an allocation is queued and confirm a valid recomputation with each reservation counted once. |
| 4. Equity and IPO depth | Indian equity corporate actions, conviction sizing within the per-stock cap, sector vulnerability and shared exposures, validated entry and recovery rules, price-only break-even and the effective sell floor with carried dividend credit, source-proven charges and tax logic, mainboard/SME IPOs with a one-lot ceiling, and benchmark evaluations. Qualify WSL packaging, Redis, Celery, Celery Beat and scoped caching under the [phase map](../technical/SYSTEM_STACK.md#how-the-parts-connect). | Prove worker-loss recovery and cache invalidation, or record the native fallback and failed gate. Test INR and whole-share sizing, stock cap, no-loss exits, sector and recovery gates and IPO lot boundaries, dated inputs, unsupported rules, corporate actions, blocked cash and point-in-time evaluation. Require documented validation evidence before publishing actionable recommendations. Confirm the app offers no execution path for trades or IPOs. |
| 5. Entertainment and memory | Deliver the first usable local Entertainment screen with folder and pasted collection import, name discovery, match corrections, marks, ratings and source-linked recommendations. Add cinema and music after the movie and show workflow, along with approved collection writes. Exercise Redis Pub/Sub for live screen refresh, the LangGraph PostgreSQL checkpointer and Store, pgvector and the local gateway with a ₹0 paid ceiling. | Check outbox replay, retrieval quality and gateway denial or keep the fallback. Verify taste-first ordering, direct Moctale links, owner confirmation above 80%, and visible cards when runtime or wallpaper is missing. Check optional source provenance where present. Exercise folder selection, import preview and correction, discovery after restart, Keep, Discard with or without a reason, and marks and ratings through the screen. Inspect stored records and verify the next run reads saved feedback. Preserve known-viewing, playlist dedupe and revoked-approval checks. |
| 6. Shopping, technology and career | [Provider-gated](../technical/PROVIDERS.md) adapters, ranked findings, saved lists, approval gates and cross-module summaries. | Compare source evidence and affordability, run the [module gates](EVALUATION.md#module-acceptance), test ranking and correction examples, and verify approval requirements for each supported external action. |
| 7. Private app readiness | Harden the private app across modules. Finish responsive layouts, authentication, forms, charts, imports, settings, notifications, recovery, accessibility and documentation. Qualify [web passkeys and linked-phone verification](../technical/SECURITY.md#later-web-and-phone-authentication) only if outside-laptop access is separately approved. Keep invitations gated on an approved mailbox-verification flow. | Run independent review and the relevant [launch requirements](../product/PRD.md#launch-requirements). Check end-to-end operation, permissions, accessibility, backup, restore and performance. Verify the private hostname and the owner's phone before enabling phone access. |
| 8. Public professional portfolio | Separate static or low-complexity public site with owner-approved content and contact behaviour. Reuse only approved professional data. | Run the public [launch requirements](../product/PRD.md#launch-requirements) against the deployed site and verify applicable consent and policy requirements. Verify isolation from the private app. |

Keep local and permitted manual paths. Any additional runtime or release tool must pass the [open-source and cost audit](../technical/TOOLING.md#supplied-repository-decisions) and the applicable functional checks. Capture release evidence locally. [Evaluation criteria](EVALUATION.md) apply per workflow. Unresolved provider, media, finance and model decisions block only the capabilities that depend on them.

For Phases 1–8, run the [applicable test types](TESTING.md#test-types-by-starting-phase) and have the owner run and sign off the [phase acceptance script](TESTING.md#owner-acceptance-scripts) before marking the phase complete.

Run the [weak-network checks](TESTING.md#slow-and-interrupted-connections) on the local foundation, first private screen, Phase 7 private release and Phase 8 public portfolio. Include connectivity recovery in phase evidence.

The [D-053 proposal](PROPOSED_MODULES.md#scope-phases-and-proposed-api-additions) places the three finance record flows in Phase 3, their comparisons in Phase 4 and Trips late in Phase 5. Add them to the phase exits only after the owner accepts the proposed scope. Phase 1 retains its separate approval gate.

## Delivery model

**Agile (Kanban) with phase gates.** After design approval, deliver Phases 1–8 in order. Each phase ends with a working increment, passed required tests, independent review clearance and the owner's sign-off. Within a phase, use a continuous task queue with one item in progress per builder and no fixed sprints. Work in small increments with tests, a branch push, independent review and follow-up fixes. Owner feedback can change the remaining queue or a later phase. [D-049](../architecture/DECISIONS.md)

Limit upfront detailed design to security, financial rules and the data model. Use requirement-to-test traceability from the V-model and risk-first ordering from Spiral. Place small changes in the current phase's queue. Record and review a decision before building a new module or changing money, permission or security rules.

### Diagrams before each phase

At the start of each phase, derive its sequence, state, ER and activity diagrams from the approved contracts. Keep Mermaid in the repository as the source of truth. After the source review, use draw.io for the UML visual copies. Figma is the workspace for responsive screen designs. Independent review checks the diagrams and settles any blocking contract conflicts before coding the affected phase. Reuse existing diagrams when they cover the required behaviour and failure paths. Detail later phases just before they start.

| Phase | Diagram scope |
|---|---|
| 1 | [Foundation diagrams](../architecture/PHASE_1_UML.md) with the existing [import flow](../design/FLOWS.md#portfolio-or-statement-import) and [job lifecycle](../architecture/SYSTEM_DESIGN.md#scheduling-and-recovery). |
| 2 | Market import, holdings and pending orders, report publication and owner alerts. |
| 3 | Statements, reconciliation, cash summaries and allocation boundaries. |
| 4 | Equity research and IPO assessment, owner-recorded applications, reservations and settlements. |
| 5 | Movie collection and ranking, cinema comparisons, music discovery and playlist authority. |
| 6 | Shopping comparisons, technology findings, career matches and approved submissions. |
| 7 | Private authentication, same-origin browser flows, approvals, recovery and operational hardening. |
| 8 | Isolated public portfolio, publication, rollback and approved contact flow. |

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
