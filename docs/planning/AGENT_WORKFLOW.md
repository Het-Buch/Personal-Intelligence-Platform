# Development and review workflow

[Project context](../architecture/CONTEXT.md) · [Tasks](TASKS.md) · [Skill inventory](../../.agents/skills/README.md)

## Responsibilities across the system

Choose the builder by task, available tools, and verifiable evidence. A model can change roles between tasks. A builder's checks are self-checks. When a change needs two independent reviews, use fresh reviewers who did not build it and record their independence.

| Work | Initial assignment | Evidence |
|---|---|---|
| Requirements, architecture and sequencing | The controller keeps requirements, decisions, interfaces and the task register aligned. An independent reviewer challenges open choices and missing user journeys. | Affected requirement IDs, constraints, alternatives and acceptance cases. |
| Figma and product design | The designer builds the first Entertainment prototype once Figma canvas tools and edit access are verified. An independent reviewer checks the delivered screens and prototype behaviour. | Editable Figma link, prototype interactions, screenshots, and checked journeys using sample data. |
| Application and data workflows | The implementation builder runs the first approved local slice. An independent reviewer examines the change and follows the verification plan. Apply the same ownership, privacy, financial, and media rules to all modules. | Exact commit, local test commands, observed application state and independent findings. |
| Integrations and release | Assign a builder and reviewer with access to the actual environment. The controller reconciles findings and verifies the release evidence. | Provider checks, cost and scope, executed tests, rollback evidence where applicable, and owner's release decision. |

Use the separate implementation and design branches and worktrees. The controller assigns nonoverlapping files or outcomes and identifies who integrates changes after owner authorisation. Keep repository content and Git metadata free of tool credits. Both roles start from [AGENTS.md](../../AGENTS.md) and use the same product documentation. The current work is design-only until the owner authorises application implementation.

## One graph and independent reviews

Use the same Code Review Graph version and one local index at `.code-review-graph/graph.db` in the canonical project checkout. Either tool may refresh it in sequence. For a review, agree the base and candidate commit, check that the canonical checkout is clean and at the candidate, and record the commit indexed by the graph. Let the assigned agent finish refreshing the graph before the other reads or refreshes it. Keep the candidate stable while reviews run. Separate worktrees use the canonical checkout for shared graph work after their changes are brought to the review candidate. Keep private transcripts, credentials, personal data and scratch files outside the index. Use local structural queries. [Code Review Graph upstream](https://github.com/tirth8205/code-review-graph).

1. **Implementation review.** Trace changed entry points, callers and persistent state. Prioritise regressions, authorisation, boundary values, concurrency, retries, idempotency and missing coverage. Read source and run relevant deterministic and end-to-end checks where the environment is available.
2. **Requirements and user-flow review.** Read the original requirement, architecture and candidate diff independently. Challenge assumptions and whole user journeys, including load, failure, accessibility where relevant, and unnecessary complexity. Use Ponytail review and verify concrete counterexamples against source and available tests.
3. **Reconcile.** Record each review independently against the same base and candidate before sharing findings. Use separate review files under `.work/reviews/<task>/` when saving local evidence. Each finding names the location, behaviour, impact and supporting evidence. The controller resolves disagreements from source and executed results, records unresolved items, and reruns affected checks after fixes.

The index contains shared code structure. Store review judgments in the review record. The graph CLI and shared index are planned for the first application diff. The current repository can be reviewed from its Markdown sources and wireframe.

## Entertainment handoff

Use [the reviewed wireframe](../design/ENTERTAINMENT_WIREFRAME.md) and [interaction design](../design/DESIGN.md#entertainment-collection) to create an editable, clickable Figma Design prototype with clearly labelled sample titles. Cover folder and pasted imports, match corrections, newly detected names, optional marks, post-watch ratings, saved picks, and the next recommendation. Show taste-first candidates and direct Moctale links. Keep records owner confirmation above 80%. Show optional runtime and wallpaper states. The internal learning reference stays out of prototype navigation. Return the Figma file and entry frame links and the paths actually exercised. Keep this deliverable at the design stage.

Canvas editing is pending verification. Use a connected design client with verified file edit access within the project budget. [Figma connection guide](https://github.com/figma/mcp-server-guide).
