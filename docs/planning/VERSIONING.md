# Versioning and change control

**Documentation baseline · 0.1.0-draft.3 · 16 December 2026**

Use Git for local change history. Keep branches and commits scoped to changes that can be reviewed and verified. A commit records work. Release approval is a separate decision with evidence. A remote repository and any publication follow owner approval.

| Versioned surface | Rule |
|---|---|
| Documentation | Tag or identify a reviewed set using docs-v followed by its version. Keep the PRD requirement IDs stable. Changes to accepted rules record a dated decision, rationale, impact and affected tests. Preserve draft status until the owner and reviewer have accepted the contents. |
| Application | Use semantic versioning once the public contract is defined. Use 0.x for development. A tagged release points to its exact source and release evidence. |
| API | Use /v1 for the initial contract. Keep compatible additions within a version and record deprecation for incompatible changes. Plan how existing clients transition. |
| Database | Number and track migrations with application releases. Test migrations against an empty database and a copy of a previous schema. Take and verify a backup before an irreversible migration and document a recovery path. |
| Rules and prompts | Track rule and prompt revisions. A decision records which revision, data snapshot and evaluation or model configuration produced it, as applicable. Re-evaluating old data creates a new decision record. |
| Dependencies, fixtures and tests | Lock direct dependency versions through the build setup when application code lands. Track fixture schemas and expected outcomes. Preserve the versions used in release evidence. |
| Research and tools | Record upstream link, resolved version and feature actually used before installing or adopting a tool. Record license, edition and local cost. Recheck licensing, dependencies, billing, permissions, data sharing and generated hooks on upgrade. |

## Changes to prior decisions

Use [DECISIONS.md](../architecture/DECISIONS.md) for accepted, proposed and open decisions. A proposed change to an accepted rule identifies its affected domains, alternatives, supporting evidence, and tests. Neither the owner’s initial suggestion nor the builder’s preferred design substitutes for evidence. When they disagree, record the issue and verify the disputed assumption with the smallest representative check. If an unresolved issue blocks an important requirement, ask for a decision before changing the boundary.

## Release record

For each release, capture the version, exact Git commit, scope, requirement IDs, migrations, regression checks, independent review outcome, remaining limitations and recovery steps. Reference the [testing standard](TESTING.md). Keep this portability record free of private source data and credentials.

## Baselines

| Version | Date | Scope |
|---|---|---|
| 0.1.0-draft.1 | 14 December 2026 | Initial design documents, cost baseline, workflow and memory specifications, tool inventory, task register, testing and versioning policy. |
| 0.1.0-draft.2 | 16 December 2026 | Full architecture, logical data and API contracts, security and recovery design, pilot dataset, evaluation gates and independent design findings. Local candidate only. Owner acceptance, application verification and release remain pending. |
| 0.1.0-draft.3 | 16 December 2026 | Twelve review findings addressed in a working draft. Phase contracts, data dictionary, provider status, threats, evaluation and owner summary await independent recheck. No release or owner acceptance. |
