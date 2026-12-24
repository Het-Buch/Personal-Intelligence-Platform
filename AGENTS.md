# Project workspace

- Keep the project root for top-level project instructions and configuration.
- Keep transcripts in docs/transcripts/. Keep requirements, architecture, and implementation plans in dedicated folders under docs/ as those documents are created.
- Keep reusable development and verification scripts in tools/.
- Run project work from within this project folder. Keep temporary scripts, downloads, logs, test outputs, and previews in .work/, grouped by task. Remove temporary files after verifying the deliverable.
- Store local personal inputs and exports under `private-data/`. Keep that folder out of Git, code indexes, fixtures, logs and external tools. Keep credentials in OS-backed secret storage.
- Use project-relative paths for internal assets. Check links and referenced files after relocating a deliverable.

## Project operating budget

- Use openly licensed project software and model components that run without a paid dependency on the existing hardware. The recurring service budget is INR 0.
- Use local or self-hosted open editions and follow the purpose-specific allowances in [D-042](docs/architecture/DECISIONS.md). The exceptions cover the existing Windows installation, GitHub code storage and Actions checks, alerts to the verified owner, permitted free data, and the owner's free Figma Education plan for screens, web and portfolio designs, and diagrams. Use synthetic examples and approved public content only in Figma and FigJam. Inbox access and public hosting require separate decisions. Check the exact version, license, required dependencies and local cost before adoption. See the [tool audit](docs/technical/TOOLING.md#supplied-repository-decisions).
- Verify data and content permissions separately. Use permitted manual imports while automated access is unresolved. Keep a model-free runtime path.

## Development workflow

- Start with [project context](docs/architecture/CONTEXT.md), the [decision register](docs/architecture/DECISIONS.md), and the [task register](docs/planning/TASKS.md) for the current scope and accepted constraints.
- Use project-local [Ponytail](.claude/skills/ponytail/SKILL.md) and [Ponytail review](.claude/skills/ponytail-review/SKILL.md). See the [skill inventory](.agents/skills/README.md) for other skills. Read the affected paths, reuse existing capabilities, and choose the smallest complete change. Preserve validation, permissions, accessibility and data integrity.
- Load the project-local [frontend-design skill](.claude/skills/frontend-design/SKILL.md) before designing, implementing, or visually reviewing any app or portfolio UI. Apply it to view-only Figma reviews while respecting the requested access scope.
- Use the project-local `venv/` for Python. The environment, temporary `.work/` files and local transcript stay outside version control.
- Follow the [development handoff](docs/planning/AGENT_WORKFLOW.md#shared-decisions-across-worktrees) and check both worktrees before changing shared decisions. Keep implementation and independent review separate. Use [tooling](docs/technical/TOOLING.md) to choose review support, then execute the acceptance checks and inspect the resulting state before marking the work complete.
- Work in the assigned branch and worktree. Keep branch names, repository content, review records, commit messages, trailers and Git identities free of tool credits. The owner is the only named author. Describe what changed and the evidence that supports it. Commit and push your assigned branch after a meaningful chunk of work or at least every two hours of active work, whichever comes first. Skip commits for trivial single edits. Every commit uses the owner's noreply identity and carries no tool credits. Merge only when the owner explicitly requests it.
- Before every GitHub push, run the [three audit passes](docs/planning/AGENT_WORKFLOW.md#before-every-github-push) on the exact outgoing commit. Read every caller with Ponytail review, use Ponytail audit for hidden bugs and performance, and apply Cloudflare's defensive security review. Record the evidence, fix blocking findings and recheck the candidate before pushing.
- Critical disagreement is mandatory. Challenge consequential assumptions from the owner and agents using the requirements and evidence. Record the reason, the strongest practical alternative, and what test or finding would change the decision.
- Follow [testing](docs/planning/TESTING.md) and [versioning](docs/planning/VERSIONING.md). Keep acceptance and release status tied to actual evidence.
- Use the [documentation index](docs/README.md) to find the current product, design and delivery documents.

## Code quality

- Read the affected code and its callers. Reuse existing components and follow the established boundaries. Keep functions focused and names descriptive. Add abstractions or dependencies only when the current requirement needs them.
- Keep every changed line tied to the task and match the surrounding style. Flag unrelated dead code in the change notes. Remove code that your change makes unused.
- Record assumptions in the commit or change notes. Ask the owner only when their answer would change the outcome. For work with multiple steps, write a short plan with a concrete verification check for each step.
- Verify changes through the normal entry points with supported inputs and existing data. Preserve ownership checks and validation at trust boundaries. Keep stored state consistent across failures, retries and concurrent operations.
- Start with a test that fails for the expected reason before fixing a bug or changing money, permission or security logic. Make it pass, run the affected tests and acceptance checks, and inspect the resulting state. Record the commands, observed outcomes and any gaps.
- The builder commits and pushes the assigned branch on the agreed cadence. The independent reviewer reviews the pushed commits and runs the relevant tests. The builder addresses findings in new commits and pushes them for recheck. Repeat until the reviewer clears the candidate. Merge only at the owner's explicit request.
