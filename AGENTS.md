# Project workspace

- Keep the project root for top-level project instructions and configuration.
- Keep transcripts in docs/transcripts/. Keep requirements, architecture, and implementation plans in dedicated folders under docs/ as those documents are created.
- Keep reusable development and verification scripts in tools/.
- Run project work from within this project folder. Keep temporary scripts, downloads, logs, test outputs, and previews in .work/, grouped by task. Remove temporary files after verifying the deliverable.
- Store local personal inputs and exports under `private-data/`. Keep that folder out of Git, code indexes, fixtures, logs and external tools. Keep credentials in OS-backed secret storage.
- Use project-relative paths for internal assets. Check links and referenced files after relocating a deliverable.

## Project operating budget

- Design the initial system and its regular operation around INR 0 per month in recurring service charges. Prefer existing hardware, local execution, open-source tools, and free services whose quotas can be enforced without billing.
- Get the user's explicit approval before activating a paid service, entering billing details, using a trial that can convert to paid, enabling paid overages, or making a paid dependency part of the required workflow.
- Document free-tier limits and the local or manual fallback when a free service is unavailable or its quota is reached.

## Development workflow

- Start with [project context](docs/architecture/CONTEXT.md), the [decision register](docs/architecture/DECISIONS.md), and the [task register](docs/planning/TASKS.md) for the current scope and accepted constraints.
- Use project-local [Ponytail](.claude/skills/ponytail/SKILL.md) and [Ponytail review](.claude/skills/ponytail-review/SKILL.md). See the [skill inventory](.agents/skills/README.md) for other skills. Read the affected paths, reuse existing capabilities, and choose the smallest complete change. Preserve validation, permissions, accessibility and data integrity.
- Use the project-local `venv/` for Python. The environment, temporary `.work/` files and local transcript stay outside version control.
- Follow the [development handoff](docs/planning/AGENT_WORKFLOW.md). Keep implementation and independent review separate. Use [tooling](docs/technical/TOOLING.md) to choose review support, then execute the acceptance checks and inspect the resulting state before marking the work complete.
- Work in the assigned branch and worktree. Keep branch names, repository content, review records, commit messages and trailers free of tool credits. The owner is the only named author. Describe what changed and the evidence that supports it. Commit, merge or push only when the owner explicitly requests that action.
- Critical disagreement is mandatory. Challenge consequential assumptions from the owner and agents using the requirements and evidence. Record the reason, the strongest practical alternative, and what test or finding would change the decision.
- Follow [testing](docs/planning/TESTING.md) and [versioning](docs/planning/VERSIONING.md). Keep acceptance and release status tied to actual evidence.
- Use the [documentation index](docs/README.md) to find the current product, design and delivery documents.
