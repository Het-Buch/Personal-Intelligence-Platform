# Design acceptance and handoff

[PRD](../product/PRD.md) · [System design](../architecture/SYSTEM_DESIGN.md) · [Database design](../technical/DATABASE_DESIGN.md) · [API contracts](../technical/API_CONTRACTS.md) · [Testing](TESTING.md) · [Implementation plan](IMPLEMENTATION_PLAN.md) · [Security](../technical/SECURITY.md) · [Evaluation](EVALUATION.md)

## Readiness on 16 December 2026

**Phase 0 remains open for owner approval.** The independent review of `docs-v0.1.0-draft.3` closed all design findings. The reviewer verified the PostgreSQL configuration after restart on 17 December 2026 and closed finding 16. T-010 is Complete and T-002 remains Draft. The first milestone uses synthetic inputs. [One-page owner summary](OWNER_SUMMARY.md)

| Area | Design status | Evidence still needed |
|---|---|---|
| Scope and product | All 22 requirement IDs mapped below. Nine cross-domain flows, global search, learning and the isolated public site have explicit boundaries. | Owner review of phase order and the open business decisions below. |
| Architecture and stack | Local API and runner, PostgreSQL 17, deterministic rules and a model-free path selected. The [full phase map](../technical/SYSTEM_STACK.md#how-the-parts-connect) names each planned capability and fallback. | Check patched interpreter, driver, wheels, DB server version, lockfile, licenses, install controls, memory and restore capacity during foundation qualification. |
| Data and API | [Phase 1–2 columns and indexes](../technical/FOUNDATION_SCHEMA.md), logical schemas, key and transaction contracts, endpoint families, pilot inputs and failure semantics specified. | Executable migrations, grants, generated schemas, query plans, role tests and concurrent replay evidence during implementation. |
| Security and recovery | [Threats by phase](../technical/SECURITY.md#trust-boundaries-and-threats), two factors, scope binding, redaction, dispatch checks, deletion and incident handling specified. | Verify control coverage, consent, independent journal storage and a timed restore before private use. |
| Evaluations | [Module pass marks](EVALUATION.md#module-acceptance), hard failures, domain comparisons, model holdouts, latency, memory and rollback criteria specified. | Build fixtures, freeze labels and execute against an actual candidate. Positive investment advice needs owner risk limits and independent historical validation. |
| UX and publishing | Screen journeys, error states and an Entertainment wireframe exist. | Detailed production screens, device and accessibility trials, browser and public deployment evidence come in their delivery phases. |

### Independent review record

**Draft 3 passed the independent recheck on 16 December 2026.** The reviewer closed findings 1–15 and 17. The tracked diff fingerprint was `041014774e5ef980` before recording this outcome. The reviewer reported 23 passes on the original isolated PostgreSQL fixture and 22 on the revised fixture. These are database pattern checks. Application migrations, production settings and the full recovery protocol need separate verification.

**Finding 16 closed on 17 December 2026.** After restarting the installed PostgreSQL service, the reviewer verified that it listens only on `127.0.0.1`, that `listen_addresses = '127.0.0.1'` is active and that `pg_hba.conf` permits only local and loopback connections.

**Draft 3 documentation checks, 16 December 2026.** Local validation matched all 22 requirement IDs and all 12 finding numbers. The catalogue contains 118 logical table names. The column dictionary covers all 26 Phase 1 and 30 Phase 2 tables. Checks also covered heading targets, table shapes, provider status labels, duplicate routes, the six additional journeys and the open task states. The 18 worked cases and 960 sizing comparisons were repeated against synthetic arithmetic. These checks do not run the application, migrations, provider integrations, browser or database harness. The prior test output fingerprint matched the review record. Independent verification of this candidate is still required.

| Finding | Changed design | Independent recheck |
|---|---|---|
| 1 | [Whole-system phase map](../technical/SYSTEM_STACK.md#how-the-parts-connect) | Follow broker, cache, pub/sub, checkpoints, vectors and gateway through their phases and fallback conditions. |
| 2 | [Tasks](TASKS.md) | T-010 is Complete following the independent recheck. T-002 stays Draft until owner approval. |
| 3 | [Database catalogue](../technical/DATABASE_DESIGN.md#core-identity-provenance-and-execution) | Trace owner settings, notifications, report revisions and partial orders to actual column contracts. |
| 4 | [Job claim permissions](../technical/DATABASE_DESIGN.md#scheduler-access-under-forced-rls) | Reproduce ownership-only denial and prove a restricted claim, no payload exposure and one fenced publication. |
| 5 | [Foundation schema](../technical/FOUNDATION_SCHEMA.md) | Compare every early table, role, key, column and access path to the phase plan. |
| 6 | [Owner scope](../technical/DATABASE_DESIGN.md#transaction-scope) | Reuse a pooled connection after commit and rollback. Test missing, empty and mismatched selectors. |
| 7 | [Owner summary](OWNER_SUMMARY.md) | Check what runs locally, what is shared and which choices remain open. |
| 8 | [Stock sizing](../product/PRD.md#position-sizing-and-diversification) | Verify the hard cap examples with zero previous exposure and sufficient free cash. Test actual quantity separately against conviction and exposure. |
| 9 | [Audit additions](../technical/TOOLING.md#additional-foundation-dependencies) | Check licences, pip bootstrap, seven-day eligibility and actual Windows target before adoption. |
| 10 | [Security controls](../technical/SECURITY.md#local-network-and-key-custody) | Review listener and Host checks, drive protection, offline key custody and restore requirements. |
| 11 | [Evaluation gates](EVALUATION.md#module-acceptance) | Check measures, fixture sizes, failure defaults and which thresholds require owner decisions. |
| 12 | [Later workflows](../design/FLOWS.md#cinema), [boundary cases](TESTING.md#required-boundary-cases) and [providers](../technical/PROVIDERS.md) | Follow all six paths through missing evidence, failure, recovery and release. No unconfirmed source is enabled. |

### Earlier draft findings

The design was challenged against the scoped discussion, the finance and API contracts, and the security and evaluation rules. The first pass found shared cash could be spent twice, incomplete commitment and report records, missing expense and media corrections, unbounded cross-domain reads, stale dispatch and unsafe backup replay. The revised design adds a joint allocation plan, typed origins, versioned reports and settings, nine minimum projections and fail-closed recovery. The second pass distinguished pending fees from stock principal, partial movie confirmations from financial confirmation, verification from outbound email, and in-flight settlement from a new dispatch. These are design corrections. [Runtime scenarios](TESTING.md#required-boundary-cases) remain unexecuted.

### Historical checks on draft 2 · 16 December 2026

| Check | Observed result | Limit |
|---|---|---|
| Document structure | Project-local Python checked 24 Markdown documents plus workspace instructions. All 378 local references resolved, including 169 Markdown heading links. All 79 tables had consistent column counts. Eight Mermaid blocks had matched fences. | This check does not render diagrams, certify external links or validate deployed screens. |
| Coverage | Matched 22 unique PRD IDs to 22 acceptance rows, 46 sequential decisions, 104 original inventory rows and nine cross-module projections. Counted 117 distinct qualified logical table names and 96 distinct method/path pairs. | A catalogue entry is a design commitment. No executable schema or API was exercised. |
| Finance and feedback examples | Independently evaluated 18 worked cases and 960 whole-share feasibility comparisons against enumeration. The worked cases included the ₹540 partial-fill remainder, ₹910 cash versus ₹900 principal, the ₹119/₹120 boundary and the strict greater-than-80% check. | Illustrative fixture fees only. No broker data, actual holdings, performance forecast or application code. |
| Environment | Project interpreter and pip inventory checked. The PostgreSQL 17 service was running, the 17.9 client was present and a loopback readiness probe succeeded. Git ignored private data, the environment, worktrees and transcript. | No database login, schema inspection, package upgrade, new dependency or private-data read. |

To reproduce the sizing cross-check, use integer paise. Vary held principal over 0, 100000, 299999, 300000 and 350000, pending over 0, 90000 and 150000, available cash over 0, 50000, 300000 and 400000, upper price over 5000, 100005, 300000 and 305000, fixed charge over 0 and 1000, and per-share charge over 0 and 10. Compare the largest qualifying quantity in 0 through 60 with the nonnegative minimum of the floored cap and fee-adjusted cash bounds. Zero quantity has no charge.

### Phase 4 stock-policy recheck

The independent stock-policy recheck passed on 19 December 2026. The reviewer verified finding 20 storage coverage, carried dividend credits for retained shares, the common sell and 180-day assessment floor, the Investments and IPO diagrams, the database ER diagram and the context links. The [Phase 4 schema](../technical/DOMAIN_SCHEMA.md#stock-decision-outputs-and-evidence) records the column contract. Entry into Phase 1 requires owner approval.

## Review boundary

The design candidate builds on the merged decision record at `207ae5e`. Phase 0 checks the documented shape of the complete system, including each module's responsibilities and workflow, data scope, failure policy, and delivery evidence. Later phases verify running features. The owner approves the phase transition.

- **Design evidence.** Review the candidate against the agreed requirements. Check links and decision anchors, trace each requirement to a contract and observable result, and challenge conflicting assumptions with synthetic counterexamples. Keep independent findings associated with the candidate revision.
- **Runtime evidence.** Exercise normal entry points with synthetic inputs, inspect rows and outcomes, then record the exact candidate, command, fixture, observed state and reviewer. Code-level checks precede UI and release checks. A document or a standalone formula establishes a contract only.
- **Production evidence.** Review the correct private or public surface. Apply the launch checklist, model/effect controls, restore drill and measured thresholds that apply. Retain the dated review and release record. [Versioning](VERSIONING.md)

## Traceability and tests

| Requirement | Design contract | Runtime scenario and expected evidence | Phase |
|---|---|---|---|
| CORE-01 | Session-derived scope, application ownership, RLS and scoped foreign keys | With two synthetic owners alter a URL, related ID, search query, export and job input. Test pooled owner A to B to unauthenticated transactions. Reads and writes cross no boundary, including direct DB checks as runtime roles. | 1 onward |
| CORE-02 | Versioned import preview, provenance and commit receipt | Concurrent confirmation and replay yield one receipt and effects. Two truly separate identical payments remain two. A stale preview or ambiguous match stays in review. In a mixed movie batch, replay a confirmed subset, then resolve remaining rows under a new revision without duplicate picks. | 1–3, 5 |
| CORE-03 | Immutable decision and evidence versions | Correct a source after a decision. Inspect supersession and confirm that historical evaluation still uses its recorded evidence and availability. | 2 onward |
| CORE-04 | Exact approval, scope, generation, audit and manual execution | Revoke approval or activate kill switch before permit. Deny any new dispatch. Simulate a lost acknowledgment after a provider effect. Record Unknown and reconcile without another automatic effect. Prove zero verification messages to an arbitrary recipient, including after an address change. Test trade and IPO flows end at owner activity. | 2, 4–7 |
| CORE-05 | Scheduler fencing, outbox and delivery policy | Crash after dispatch commit, expire a lease and let the old worker return. One current result and logical alert effect survive. Remove a member who queued an export and deny the stale job at publication. Wake after missed sessions and verify freshness and redacted owner email. Change the data or destination between publication and dispatch and verify the stale intent is suppressed. | 1–2, 7 |
| CORE-06 | Scoped preferences, authorised threads and source-linked retrieval | Persist a correction, resume the appropriate thread, delete the source and exercise cache, index and pending-result invalidation. Exercise each of the [nine projections](../technical/API_CONTRACTS.md#permitted-cross-module-projections) and prove global search suggestions, counts and cached previews are scoped. Service-only movie inference cannot appear in user output. | 5 onward |
| NFR-01 | Local zero-cost baseline and bounded exception list | Verify dependency and model artifacts by exact version/license. Run on the target laptop with disabled hosted dependencies. CI with synthetic data fits the approved allowance and can be stopped safely. | Each phase |
| NFR-02 | Credentials and file scope, privacy propagation, encrypted recovery | Delete a scope during a job and deny pending export and derived reads. Restore a pre-deletion snapshot in quarantine, with a lost journal, a truncated but intact prefix and a complete journal. Include post-snapshot effects and obsolete grants. Verify quarantine or correct replay, files/indexes and audit retention. | 1, 7 |
| NFR-03 | Freshness, graceful degradation and accessible workflows | Exercise provider outage, stale inputs, invalid forms, keyboard, screen reader and narrow layout. Measure job lag, latency and memory with a declared representative fixture. | 2, 5, 7 |
| NFR-04 | Builder, independent reviewer and executed evidence | Reviewer traces the actual candidate to requirements and challenges high-impact branches. Record which checks ran and their outcomes before phase acceptance. | Each phase |
| INV-01 | Security/listing identity, verified fills, immutable lot/corporate-action history | Import an opening snapshot and overlapping fills from two accounts. Preserve quantities, historical fees and known or unknown basis. Add, edit and remove index and security watch entries. An index never yields a buy quantity. Verify a split does not duplicate capital or rewrite fills. | 2, 4 |
| INV-02 | Versioned stock rules, freshness, conviction sizing, sector and shared exposures, and manual execution | Existing principal ₹1,000 and five pending shares at ₹300 leave ₹500. Two confirmed fills at ₹280 leave ₹540, with three pending at ₹300. A ₹900 order with ₹10 fees consumes ₹910 cash and ₹900 stock headroom. Test cross-listing reconciliation, quantity-dependent charges, a heavy and vulnerable sector returning Wait, verified entry stabilisation, the dividend threshold, and a below-break-even holding staying Hold. Check stale inputs and reference MACD/RSI fixtures. | 2, 4 |
| INV-03 | Point-in-time outcomes and benchmark revision | Replay on chronological data with model/feature parameters frozen. Future publications and revised bars known later cannot influence the original decision. Score each 30/90/180-day checkpoint with coverage and kind. | 4 |
| IPO-01 | Verified issue terms, risk, one-lot-per-issue limit and cash ledger | Recommend at most one verified lot even when more are affordable. The full lot can exceed the ₹3,000 stock cap when safe cash covers it. Confirm partial allotment, actual debit and released remainder. After listing, a position over cap allows no new buy. | 4 |
| EXP-01 | Ledger reconciliation, safe-cash status and inclusion revisions | Cash ₹20,000 less a verified ₹560 debit and ₹900 pending stays ₹18,540 when the bank summary starts including the ₹560. An own transfer spanning mismatched account cutoffs cannot create extra cash. Card detail replaces its surrogate and refunds cannot exceed the original amount. Undo a payee-wide rule and exercise ₹119 versus ₹120 after rejecting a ₹100 expense under D-038. | 3 |
| MOV-01 | Names-only grants, verified identity, shortlist, attestation and feedback | Replay Keep with the same candidate. Preserve a single pick and unchanged watch state. Exact 80% contradicts confirmation. Missing runtime/art leaves the title visible. Folder revocation stops publishing names. Reversing one of two Keeps preserves the other pick and watch state. A newer rating prevents an older ranking becoming current. | 5 |
| CIN-01 | Dated showtime, cost breakdown and separate feedback channels | An old time or incomplete quote shows its limits. Venue rejection leaves movie taste unchanged. | 5 |
| MUS-01 | Provider/recording identity, playback vs express taste and effect policy | Skip does not imply dislike. Duplicate discovery or revoked playlist grant produces no duplicate or stale write. Prove recovery from uncertain provider response. | 5 |
| SHP-01 | Variant and seller evidence, full cost and decision history | Compare same product at two sellers with independent terms. An incomplete quote or unverified promotion cannot produce a definitive ranking or discount claim. Save a finding, verify no satisfaction or saving is inferred, then record an actual comparable purchase and explicit feedback. | 6 |
| TEC-01 | Versioned findings and development boundary | A new advisory creates an evidence-backed finding. The dependency versions and deployment state change only through the release workflow. | 6 |
| CAR-01 | Verified opening, approved CV revision and exact application effect | Dismiss an opening and verify zero applications and zero recruiter outcomes. A changed CV or closed opening blocks queued submission. Record an unknown rejection reason as unknown. Prove the current receipt or reconciliation state. | 6 |
| WEB-01 | Separate content approval, deployment and minimal contact store | Verify deployed artifact hash, isolated credentials, no private identifiers, keyboard/mobile, metadata, deletion of a contact request and rollback. | 8 |

## Decisions and validation gates

| Decision or task | Still required | Safe default until resolved |
|---|---|---|
| D-007, D-043 and T-004 | Owner accepts the phase transition. Qualify exact package versions, operating limits and a supported Windows environment during Phase 1. | Start with the documented synthetic fixtures only after authorisation. Keep brokers, hosted jobs, models and mobile access off. |
| D-012, D-046 and T-005 | Follow the [provider register](../technical/PROVIDERS.md). Obtain a permitted file, verify its rights, layout, calendar and evidence quality. | Use the [internal pilot contract](../technical/TECHNICAL_REQUIREMENTS.md#pilot-input-contract). An unverified or stale quote cannot drive an actionable result. |
| D-012, D-032 and D-038 | The stock policy is confirmed. Validate the calibrated entry, sector, recovery and exit rules, charges and tax evidence, current cash coverage and outcome methods. Confirm the expense rules and qualify permitted feeds. | Keep the first slice descriptive. Withhold actionable buys and IPO sizing when required evidence is missing. |
| D-013, D-025, D-036 and D-039 | Confirm ETF eligibility, movie/cinema gate scope, verified release-year source, rights and safe local-picker implementation. | Exclude unapproved opportunity classes and unverified source integrations. Preserve manual Moctale and metadata evidence path and owner review. |
| D-009, D-031 and T-009 | Evaluate model-free retrieval, candidate models and optional vector index on labelled fixtures. Verify laptop resources, usage budget and privacy. | Use scoped text and structured facts. Omit additional ranking context safely if it cannot be verified. |
| D-012, D-014 and D-045 | Ratify alert and approval policy, backup location and retention. Demonstrate cooldown, build controls, deletion, restore and measured performance. Review phone access separately. | Use [engineering limits](../technical/SECURITY.md) on synthetic data. No unverified external action or private-data release. |
| WEB-01 and D-042 | Choose eligible hosting separately and approve content, asset rights and contact data handling. | Keep public portfolio at the design stage with an isolated publication boundary. |
| D-048 | Decide the music source, first screen, inbox and hosting exceptions, repository visibility and WSL separately. | Existing exceptions remain narrow. No inbox access, public deployment, unapproved installations or assumed trade limits. |

## Screen review on 24 December 2026

The accepted visual revision has 131 distinct screens. It contains 129 web screen designs and 111 phone-app designs, with 984 total variants across desktop, tablet, phone browser, phone app, light and dark. Counts agree between the [Figma design](https://www.figma.com/design/VdpcccgK8ubLnm0v4RUZnU) and local preview. This evening recheck covers the four new module corrections and the earlier sign-in and IPO application fixes. The owner accepted this visual revision on 24 December 2026.

| Item | Review verdict |
|---|---|
| Pocket icon | Approved for design. Checked the approved artwork in the sign-in and app frames. |
| Black and marigold theme | Approved for design. The palette remains consistent in the reviewed light and dark surfaces. |
| Screens | Corrected designs pass the scoped visual and written-rule recheck. [D-053](../architecture/DECISIONS.md) remains proposed. |

- **New modules.** The savings comparison puts tax and liquidity assumptions next to the scenario. Independent arithmetic reproduces the four five-year illustrations and the PPF projection under their stated fixture conventions. Insurance lists specify the reporting period, metric and eligible cohorts. Wait-and-save copy checks both timing and surplus. Trips labels Wikipedia counts as page views. Retain dated evidence and qualify calculations and data rights before live use. [Proposed acceptance cases](PROPOSED_MODULES.md#proposed-acceptance-checks).
- **Invite, registration and temporary email.** The screens show a separate mailbox confirmation step and a generic refusal state. The copy states that an opened link does not prove mailbox control and avoids guessing from names. The manual email flow and additional provider-format rules stay gated. [Mailbox admission](../technical/SECURITY.md#account-enrolment-and-mailbox-admission).
- **Web sign-in, phone linking and recovery.** The web step-up screen asks for the password and code when needed. Pairing starts on the laptop with verification, then asks for phone consent. The recovery screen shows ten longer sample codes suited to the security contract. Finding 29 changes the future credential acceptance test to proof of the linked device. Finding 30 records the proposed later email format rules. [Browser controls](../technical/SECURITY.md#authentication-and-browser) · [Later authentication](../technical/SECURITY.md#later-web-and-phone-authentication).
- **Record an application.** The screen now says safe-to-invest cash is worked out again when the result is recorded. It avoids promising a change in the amount. [Financial flow](../design/FLOWS.md#expenses-to-investable-cash).

Findings 26–28 on the earlier enrolment design are addressed in [D-052](../architecture/DECISIONS.md), the [allowlist and enrolment contract](../technical/SECURITY.md#account-enrolment-and-mailbox-admission) and the new [first-owner setup sequence](../architecture/PHASE_1_UML.md#first-owner-enrolment-on-the-laptop). The four additional authentication and file cases are in the [test plan](TESTING.md#required-boundary-cases). All checks here are design evidence. Runtime tests begin after implementation is authorised.

**Owner approval remains pending.** On 24 December 2026 the owner asked for review and document updates while they complete their own review, and said “don't start building Phase 1 until I say yes.” T-002, T-004 and T-013 remain pending. The scope approved for this handoff is documentation and a read-only Figma review.

## First slice handoff

1. Review the architecture, database and API contract together, including the least-privilege role matrix, local job lifecycle and recovery boundaries.
2. Use the [synthetic pilot contract](../technical/TECHNICAL_REQUIREMENTS.md#pilot-input-contract) and [laptop trial](EVALUATION.md#laptop-trial). Include two owners, repeated imports, NSE/BSE aliases, missing prices and a simulated restart. Qualify dependencies during Phase 1. Real feeds, real data and model selection are separate gates.
3. Record the candidate revision, independent findings and owner's design acceptance in the task register before starting application implementation. Keep later phase gates attached to their affected flows.
