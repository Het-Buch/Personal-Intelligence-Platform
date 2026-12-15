# Development tooling and research inventory

The owner supplied a collection of repos and skills from videos and articles, with specific requests to use Ponytail and consider tools including code-review-graph. Select the tools that meet an actual project need. Keep the design and implementation usable with zero recurring service charges.

See the [project skill inventory](../../.agents/skills/README.md) and [development and review workflow](../planning/AGENT_WORKFLOW.md) for checked-in skill versions and review ownership.

## Tool usage plan

| Tool or source | Project role and status |
|---|---|
| [Ponytail](https://github.com/DietrichGebert/ponytail) | Applied through the project rules as a development and design method. Prefer existing capabilities and only introduce infrastructure or code needed for the approved workflow. Its review guidance complements the independent reviewer. |
| [code-review-graph](https://github.com/tirth8205/code-review-graph) | The project has the query skill. The CLI, index and shared refresh workflow are planned for the first application diff. Both tools will use the same local graph for callers, tests and affected context. Compare its output against source review, measure setup cost, and check that private transcripts, environments and local data are excluded. The upstream installer can modify agent configuration and hooks, so preview its changes before adopting integration. Use local defaults and keep graph artifacts outside versioned product files. |
| find-skills and grill-me | Project skills for discovering candidates and probing unresolved decisions. Use targeted questions when existing evidence cannot resolve a design decision. |
| [Figma](https://github.com/figma/mcp-server-guide) | The official connector supplies the selected file creation, canvas editing, screen design and prototyping skills. Verify edit access and actual prototype navigation in the assigned client. Figma is not open source, so [D-042](../architecture/DECISIONS.md) replaces it with Penpot, an open-source design tool, or screens built in code. |
| agent-browser, Playwright MCP and Anthropic frontend-design | The official frontend-design and agent-browser skill files are present. Evaluate a browser runtime for owned app flows when they exist. Inspect saved state and permission behaviour as part of the executed checks. |
| [Alibaba OpenCodeReview](https://github.com/alibaba/open-code-review) | Evaluate on a representative application diff as a separate review aid. Compare actionable, verified findings and false positives against the two independent reviews. Use a sanitised fixture and verify any model calls, source handling and recurring cost before real code. |
| Development-session memory | Use curated project context, decisions, tasks and recorded checks now. Assess any session-memory tool against scope, portability, privacy and cost when there is a demonstrated gap. Product memory is separate. |
| [MobSF](https://github.com/MobSF/Mobile-Security-Framework-MobSF), [OWASP ZAP](https://github.com/zaproxy/zaproxy) and [SafeLine WAF](https://github.com/chaitin/SafeLine) | Evaluate MobSF against an owned packaged mobile app, ZAP for defensive checks of the owned web app, and SafeLine as a web application firewall for a justified internet-facing deployment. Access controls remain enforced in the app and database. |
| GitHub Actions, push protection, approved build scripts and release cooldown | Candidate Level 2 release controls. Use reviewed build scripts, confirm push-protection availability for the actual repository, and choose the owner, duration and exception process for a release cooldown. Retain local regression and secret checks. [GitHub push protection](https://docs.github.com/en/code-security/concepts/secret-security/push-protection). Under D-042 the checks run on the laptop through pre-commit hooks, and gitleaks blocks secrets. |
| LangGraph, PostgreSQL checkpointer/store, Redis/Celery and Tenacity | Runtime candidates. See [memory](MEMORY.md) and [technical requirements](TECHNICAL_REQUIREMENTS.md) for triggers, verification, and free-first alternatives. |
| LiteLLM, Langfuse, promptfoo and E2B | Route models, trace, evaluate and isolate code execution respectively where they solve an agreed problem. Pin versions, exercise privacy and failure paths, and confirm the fit within the operating budget. Under D-042 use LiteLLM's open-source part, self-host Langfuse only on a machine with enough memory, and use a local container instead of E2B's hosted service. |
| Docker and Railway | Use Docker Engine and Compose inside WSL. Railway is not used under D-042, so all jobs run on the laptop. |

## Supplied repository decisions

The 40 names below are from the original research list. Each has a baseline decision. A conditional item needs its stated trigger and a small evaluation. For any adoption, confirm the exact upstream, version, licence, permissions, data handling and cost first.

| # | Supplied name | Baseline decision | Rationale or evaluation trigger |
|---|---|---|---|
| 1 | learn-claude-code | Reference | Use for learning about agent workflows. The project already has a delivery workflow. |
| 2 | karpathy-skills | Reference | Check individual guidance when it answers a specific engineering question. Project-local Ponytail already covers the default. |
| 3 | superpowers | Skip for baseline | The project already defines planning, review, testing and worktree handoff. |
| 4 | ponytail | Use now | Use the pinned Ponytail and Ponytail review skills for lean changes and review. |
| 5 | gstack | Skip for baseline | The project already has a design handoff, independent review and release gates. |
| 6 | ECC | Skip for baseline | A broad agent bundle overlaps the selected skills. Revisit only a specific missing workflow. |
| 7 | oh-my-claudecode | Skip for baseline | Use explicit builder and reviewer assignments. A separate orchestration layer has no measured benefit yet. |
| 8 | Archon | Skip for baseline | The two-agent development handoff and local runtime job design already cover current needs. |
| 9 | taste-skill | Reference | Consider individual design guidance when a brief has a specific gap. Frontend-design and Figma cover the current prototype. |
| 10 | anthropics skills | Use now | Use the pinned official frontend-design skill. Select additional skills by task. |
| 11 | mattpocock skills | Use now | Use the pinned grill-me and grilling skills for an owner-requested design interview. |
| 12 | wshobson agents | Skip for baseline | Start with the project review roles. Consider an individual specialist only for a defined need. |
| 13 | claude-plugins | Reference | Use verified official plugins by capability. Figma is the current design connector. |
| 14 | addyosmani skills | Reference | Consider a specific skill if an existing planning, testing or release check is inadequate. |
| 15 | ui-ux-pro-max | Reference | Use as optional design research. Keep the project brief, wireframe and front-end design skill as the working inputs. |
| 16 | awesome-claude-skills | Reference | Use for discovery and verify each candidate at its upstream source. |
| 17 | planning-with-files | Skip for baseline | The PRD, decisions, task register and handoff already persist planning in the repo. |
| 18 | claude-mem | Skip for baseline | Use shared Markdown for development context. Revisit if a real handoff loses important context. |
| 19 | codegraph | Skip for baseline | Pilot the requested shared Code Review Graph first. Evaluate a second structural tool only if it misses needed relationships. |
| 20 | graphify | Skip for baseline | Keep one structural index for the first application diff. Revisit if the index misses useful relationships. |
| 21 | repomix | Conditional | Consider a sanitised repository snapshot if a reviewer cannot access the checkout. Verify the file allowlist before export. |
| 22 | agentmemory | Skip for baseline | The curated project docs are the shared development memory. Runtime product memory has its own design. |
| 23 | beads | Skip for baseline | Use the existing task register until linked work needs a richer dependency tracker. |
| 24 | multica | Skip for baseline | The agents can work in separate branches or worktrees and hand off through Git. |
| 25 | firecrawl | Conditional | Consider only for permitted public sources where a simpler source adapter fails. Verify access terms, quotas and local fallback. |
| 26 | cc-switch | Skip for baseline | Separate project folders already give each tool scoped setup. |
| 27 | context7 | Conditional | Evaluate for a concrete versioned documentation lookup if upstream docs are hard to retrieve. Check free access and data scope. [Context7 upstream](https://github.com/upstash/context7) |
| 28 | vibe-kanban | Skip for baseline | Keep worktree ownership and the task register as the coordination path. |
| 29 | github-mcp | Conditional | Evaluate read-only issue and pull-request access after an owner-approved remote exists. Local Git and direct review cover the current repo. [GitHub MCP upstream](https://github.com/github/github-mcp-server) |
| 30 | playwright-mcp | Conditional | Try on the first running UI if it helps exploratory browser checks. Prefer one interactive browser tool for the pilot. Automated Playwright tests are a separate test-plan decision. [Playwright MCP upstream](https://github.com/microsoft/playwright-mcp) |
| 31 | serena | Conditional | Evaluate symbol navigation only if the shared graph and ordinary source navigation leave a recurring gap. |
| 32 | claude-code-router | Skip for baseline | Development uses the existing sessions. Any product model routing follows the technical requirements. |
| 33 | awesome-mcp-servers | Reference | Use for discovery only. Verify an individual server through its official source before adoption. |
| 34 | system-prompts-ai | Reference | Treat public prompt examples as research. Use project-owned, versioned policy and evals for runtime behaviour. |
| 35 | best-practice | Reference | The supplied name is ambiguous. Project rules are the current source for development practices. |
| 36 | codex-plugin-cc | Skip for baseline | The existing project folders cover the current workflow. The supplied name needs an exact upstream before any future evaluation. |
| 37 | claude-hud | Skip for baseline | An optional display add-on has no required project role. |
| 38 | rtk | Conditional | Measure terminal output size first. Consider a scoped pilot if output volume is a recurring cost or comprehension problem. |
| 39 | headroom | Conditional | Verify the intended repo and measure context overhead before considering it. Keep complete evidence for review and verification. |
| 40 | caveman | Skip for baseline | Ponytail and existing project instructions already cover concise working communication. |

Preserve the original research context in the [discussion transcript](../transcripts/Full%20Discussion%20Transcript.html). Record an adoption decision only after demonstrating a concrete benefit for the task and verifying code access, permissions, data handling, free-tier constraints and removability.
