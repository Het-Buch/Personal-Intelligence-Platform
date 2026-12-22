# Project documentation

**Personal Intelligence Platform · 0.1.0-draft.3 · 16 December 2026**

Start with the [one-page owner summary](planning/OWNER_SUMMARY.md). Compare [design readiness and open decisions](planning/DESIGN_ACCEPTANCE.md#readiness-on-16-december-2026) with the [PRD](product/PRD.md) and [decision register](architecture/DECISIONS.md). The design is a draft. Independent review and owner approval remain open.

| Topic | Document |
|---|---|
| Product scope, module rules, and acceptance criteria | [PRD](product/PRD.md) |
| Interaction design and critical workflows | [Design](design/DESIGN.md) · [Flows](design/FLOWS.md) · [Entertainment wireframe](design/ENTERTAINMENT_WIREFRAME.md) |
| System boundaries, runtime and decisions | [System design](architecture/SYSTEM_DESIGN.md) · [Phase 1 diagrams](architecture/PHASE_1_UML.md) · [Architecture](architecture/ARCHITECTURE.md) · [Context](architecture/CONTEXT.md) · [Decisions](architecture/DECISIONS.md) |
| Data, interfaces, stack and memory | [Database design](technical/DATABASE_DESIGN.md) · [Phase 1–2 data dictionary](technical/FOUNDATION_SCHEMA.md) · [Phase 3–8 data dictionary](technical/DOMAIN_SCHEMA.md) · [Provider register](technical/PROVIDERS.md) · [API contracts](technical/API_CONTRACTS.md) · [Full system stack](technical/SYSTEM_STACK.md) · [Technical requirements](technical/TECHNICAL_REQUIREMENTS.md) · [Memory](technical/MEMORY.md) · [Tooling](technical/TOOLING.md) |
| Security, data recovery and measurable release criteria | [Security and recovery](technical/SECURITY.md) · [Evaluation gates](planning/EVALUATION.md) · [Pilot data contract](technical/TECHNICAL_REQUIREMENTS.md#pilot-input-contract) |
| Delivery order, current work and release evidence | [Design acceptance](planning/DESIGN_ACCEPTANCE.md) · [Implementation plan](planning/IMPLEMENTATION_PLAN.md) · [Tasks](planning/TASKS.md) · [Testing](planning/TESTING.md) · [Versioning](planning/VERSIONING.md) · [Agent workflow](planning/AGENT_WORKFLOW.md) |

The workspace follows [AGENTS.md](../AGENTS.md), including the ₹0 recurring-cost baseline, independent review, and mandatory challenge of consequential assumptions. The local [discussion transcript](transcripts/Full%20Discussion%20Transcript.html) contains the source discussion and figures. It stays on the owner's machine and outside Git.

The design candidate defines the end-to-end architecture, logical schema, interfaces and verification plan. Its [open gates](planning/DESIGN_ACCEPTANCE.md#decisions-and-validation-gates) identify unresolved choices, owner acceptance and evidence required by phase.
