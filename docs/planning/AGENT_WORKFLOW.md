# Development and review workflow

[Project context](../architecture/CONTEXT.md) · [Tasks](TASKS.md) · [Skill inventory](../../.agents/skills/README.md)

## Responsibilities across the system

Choose the builder by task, available tools, and verifiable evidence. A model can change roles between tasks. A builder's checks are self-checks. When a change needs two independent reviews, use fresh reviewers who did not build it and record their independence.

| Work | Initial assignment | Evidence |
|---|---|---|
| Requirements, architecture and sequencing | The controller keeps requirements, decisions, interfaces and the task register aligned. An independent reviewer challenges open choices and missing user journeys. | Affected requirement IDs, constraints, alternatives and acceptance cases. |
| Product design | The designer works from repository requirements and uses Figma Education for screens, web and portfolio designs. An independent reviewer checks the screens and prototype behaviour. | Reviewed design artifact, prototype interactions, screenshots where applicable, and checked journeys using synthetic examples. |
| Application and data workflows | The implementation builder runs the first approved local slice. An independent reviewer examines the change and follows the verification plan. Apply the same ownership, privacy, financial, and media rules to all modules. | Exact commit, local test commands, observed application state and independent findings. |
| Integrations and release | Assign a builder and reviewer with access to the actual environment. The controller reconciles findings and verifies the release evidence. | Provider checks, cost and scope, executed tests, rollback evidence where applicable, and owner's release decision. |

Use the separate implementation and design branches and worktrees. The controller assigns nonoverlapping files or outcomes and identifies who integrates changes after owner authorisation. Keep assistant authorship credits out of repository content and Git metadata. Both roles start from [AGENTS.md](../../AGENTS.md) and use the same product documentation. The current work is design-only until the owner authorises application implementation.

Commit and push your assigned branch after a meaningful chunk of work or at least every two hours of active work, whichever comes first. Skip commits for trivial single edits. Every commit uses the owner's noreply identity and carries no tool credits. Merge only when the owner explicitly requests it.

## Shared decisions across worktrees

Before changing a shared requirement, compare the current decision register and relevant requirements in both worktrees, including uncommitted changes. Use the owner's confirmed requirements as the authority. Record open technical choices as proposals and keep verified facts separate from untested plans. Check decision IDs in both worktrees before allocating a new one.

Assign one owner to update each shared contract. Independent review can challenge it and supply evidence. Reconcile conflicting drafts in one handoff before they drive dependent implementation. Record the accepted decision and update its affected requirements, design and tests together. The owner authorises integration between branches.

### Reconciliation at the current handoff

Both worktrees started from commit `3641a24`. The merge on 15 December 2026 reconciled the shared work. The owner clarified the Figma allowance on 19 December 2026. The repository documents are the reviewed source of truth. The FigJam board is the visual view of the system design.

| Topic | Shared position or issue to reconcile |
|---|---|
| Cost and licensing | The accepted requirement is open-source project tools and zero recurring service charges, with the full production scope and the free exceptions in [D-042](../architecture/DECISIONS.md). Verify any model and dependency before adoption. |
| Design, hosting and CI | D-042 allows the owner's free Figma Education plan for app screens, web and portfolio design, and diagrams. Keep private data local. Railway stays out. GitHub Actions mirrors the local tests and security checks. |
| Equity scope and limits | The owner confirmed Indian equities only and a ₹3,000 buy cap per stock. Both worktrees record this rule. Follow D-034 and D-035 for stocks and D-040 for IPO sizing. |
| Stack detail | The [full system stack](../technical/SYSTEM_STACK.md) names frameworks and phases and stays Proposed in D-041. Candidate status alone grants no approval. Check each exact component against the [tool audit](../technical/TOOLING.md#supplied-repository-decisions). Review the choices against requirements, hardware and executed checks before accepting them. |

## One graph and independent reviews

The builder runs local checks, commits, and follows the [pre-push audit](#before-every-github-push) on the agreed cadence. The independent reviewer checks the pushed candidate and runs the relevant tests. Submit fixes as new commits and repeat review and execution until the reviewer clears the candidate. Merge only at the owner's explicit request.

In each push's change notes, record one concrete simplification made using Ponytail and the test-first evidence for the change. For work that does not change application behaviour, record the checks run and why a failing application test did not apply. The reviewer records Ponytail review findings and graph evidence separately when available.

Use the same Code Review Graph version and one local index at `.code-review-graph/graph.db` in the canonical project checkout. Either tool may refresh it in sequence. For a review, agree the base and candidate commit, check that the canonical checkout is clean and at the candidate, and record the commit indexed by the graph. Let the assigned agent finish refreshing the graph before the other reads or refreshes it. Keep the candidate stable while reviews run. Separate worktrees use the canonical checkout for shared graph work after their changes are brought to the review candidate. Keep private transcripts, credentials, personal data and scratch files outside the index. Use local structural queries. [Code Review Graph upstream](https://github.com/tirth8205/code-review-graph).

1. **Implementation review.** Trace changed entry points, callers and persistent state. Prioritise regressions, authorisation, boundary values, concurrency, retries, idempotency and missing coverage. Read source and run relevant deterministic and end-to-end checks where the environment is available.
2. **Requirements and user-flow review.** Read the original requirement, architecture and candidate diff independently. Challenge assumptions and whole user journeys, including load, failure, accessibility where relevant, and unnecessary complexity. Use Ponytail review and verify concrete counterexamples against source and available tests.
3. **Reconcile.** Record each review independently against the same base and candidate before sharing findings. Use separate review files under `.work/reviews/<task>/` when saving local evidence. Each finding names the location, behaviour, impact and supporting evidence. The controller resolves disagreements from source and executed results, records unresolved items, and reruns affected checks after fixes.

Before the first Phase 1 push, verify the exact CLI release, licence, dependency and local cost under D-042, then install the pin in project `venv/`. Apply explicit exclusions for `private-data/`, `venv/` and `.work/` in the indexer. Verify that the resulting index omits those paths and the local transcript, using its path inventory or synthetic canaries. Confirm `.code-review-graph/` is ignored by Git. Build on the first application diff and compare an actual graph result with source. Record the candidate commit, pin, commands, exclusion evidence and usefulness in the review record, then update D-016 to Accepted or Rejected. Store review judgments outside the shared structural index.

## Before every GitHub push

Identify the current remote tip and the exact local head for each branch being pushed. Review the full outgoing range, including any unpushed commits. For a new branch review from its verified fork point, or from the root on the first publication. For a tag, check its target and annotation and review any history it publishes. Run these three passes in order on the same candidate.

1. **Ponytail review.** Read the change, every caller of changed code, its callees, affected entry points and tests. Check imports, route registration and scheduled or configuration-driven entry points as applicable. Use search or the qualified graph to find callers and confirm the results in source. For documentation, trace incoming references and the related contracts.
2. **Ponytail audit.** Map the repository, then trace affected and high-risk paths through adjacent modules. Look for hidden bugs, repeated work, unnecessary allocations, slow queries, excess dependencies and missing failure coverage. Confirm a correctness finding from source or a focused test. Measure significant performance claims at the intended workload. Record the coverage and remaining gaps.
3. **Cloudflare security review.** Apply the [read-only review method](https://github.com/cloudflare/security-audit-skill/blob/ff8913ca900023b4b50b7d0db54fb9c321d7d29f/skills/security-audit/DIFF-REVIEW.md#inside-an-existing-reviewer) to the outgoing source and [project threat model](../technical/SECURITY.md#trust-boundaries-and-threats). Trace changed inputs to sensitive operations and compare checks across routes, workers, and retry paths. Check scope, permissions and RLS, secrets, file and network boundaries, dependencies and CI configuration as applicable. Distinguish verified control failures from hardening suggestions and unresolved findings. Use the existing local defensive checks and keep detailed findings private.

Save the base, head, inspected paths, disposition of each pass and applicable test commands and outcomes in `.work/reviews/`. For documentation-only changes assess security and workflow consequences and record which application checks have no target. Resolve blocking findings and rerun affected checks against the final head. Hold the push if a required check is blocked or a blocking finding remains. The cadence applies once the candidate clears this gate. See [D-050](../architecture/DECISIONS.md).

## Screen design ownership

The assigned designer authors the responsive web and mobile screens in Figma using synthetic data. A separate reviewer checks them against the [PRD](../product/PRD.md), [flows](../design/FLOWS.md) and [API contracts](../technical/API_CONTRACTS.md) and records findings on the existing designs. This design work can run alongside Phase 1 and is required before implementing the corresponding screens.

## Entertainment handoff

Use [the reviewed wireframe](../design/ENTERTAINMENT_WIREFRAME.md) and [interaction design](../design/DESIGN.md#entertainment-collection) for a local click-through with clearly labelled sample titles. Cover folder and pasted imports, match corrections, newly detected names, optional marks, post-watch ratings, saved picks, and the next recommendation. Show taste-first candidates and direct Moctale links. Keep records owner confirmation above 80%. Show optional runtime and wallpaper states. The internal learning reference stays out of prototype navigation. Record the entry screen, local artifact and paths actually exercised. Keep this deliverable at the design stage.

Use the local Markdown prototype as the working artifact. An editable design tool may be evaluated when its open edition runs on existing hardware without a paid dependency.
