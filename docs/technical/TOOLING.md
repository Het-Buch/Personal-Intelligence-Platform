# Development tooling and research inventory

The owner supplied a collection of repos and skills from videos and articles, with specific requests to use Ponytail and consider tools including code-review-graph. Select the tools that meet an actual project need. Keep the design and implementation usable with zero recurring service charges.

See the [project skill inventory](../../.agents/skills/README.md) and [Claude Code and Codex workflow](../planning/AGENT_WORKFLOW.md) for checked-in skill versions and review ownership.

## Tool usage plan

| Tool or source | Project role and status |
|---|---|
| [Ponytail](https://github.com/DietrichGebert/ponytail) | Applied through the project rules as a development and design method. Prefer existing capabilities and only introduce infrastructure or code needed for the approved workflow. Its review guidance complements the independent reviewer. |
| [code-review-graph](https://github.com/tirth8205/code-review-graph) | The project has the query skill. The CLI, index and shared refresh workflow are planned for the first application diff. Both tools will use the same local graph for callers, tests and affected context. Compare its output against source review, measure setup cost, and check that private transcripts, environments and local data are excluded. The upstream installer can modify agent configuration and hooks, so preview its changes before adopting integration. Use local defaults and keep graph artifacts outside versioned product files. |
| find-skills and grill-me | Project skills for discovering candidates and probing unresolved decisions. Use targeted questions when existing evidence cannot resolve a design decision. |
| agent-browser, Playwright MCP and Anthropic frontend-design | The official frontend-design and agent-browser skill files are present. Evaluate a browser runtime for owned app flows when they exist. Inspect saved state and permission behaviour as part of the executed checks. |
| Alibaba Open Code Review | Evaluate as an additional independent review tool when application code exists. Confirm the exact upstream, required access, local processing and budget before configuring it. |
| Codex development-session memory | Use curated project context, decisions, tasks and recorded checks now. Assess any Claude-mem analogue against scope, portability, privacy and cost when there is a demonstrated gap. Product memory is separate. |
| MobSF, OWASP ZAP and SafeLine WAF | Research examples. Evaluate MobSF if a packaged mobile app exists, a defensive web scan for the private app when it is ready, and a WAF if a deployed surface justifies one. |
| GitHub Actions, push protection, approved build scripts and release cooldown | Candidate repository and release controls. Confirm pricing and platform entitlement before relying on hosted checks. Local verification is available. Decide owner, scope and policy before enabling a cooldown. |
| LangGraph, PostgreSQL checkpointer/store, Redis/Celery and Tenacity | Runtime candidates. See [memory](MEMORY.md) and [technical requirements](TECHNICAL_REQUIREMENTS.md) for triggers, verification, and free-first alternatives. |
| LiteLLM, Langfuse, promptfoo and E2B | Route models, trace, evaluate and isolate code execution respectively where they solve an agreed problem. Pin versions, exercise privacy and failure paths, and confirm the fit within the operating budget. |
| Railway | Optional free experimentation only. Local execution remains the baseline. A scheduled cloud job must satisfy documented quota and availability constraints. |

## Supplied repository names

Names below are transcribed from the user's research list. A short name can describe multiple upstream projects. Resolve owner, URL, licence, release and supported host before installing any candidate.

| # | Name | # | Name |
|---|---|---|---|
| 1 | learn-claude-code | 21 | repomix |
| 2 | karpathy-skills | 22 | agentmemory |
| 3 | superpowers | 23 | beads |
| 4 | ponytail | 24 | multica |
| 5 | gstack | 25 | firecrawl |
| 6 | ECC | 26 | cc-switch |
| 7 | oh-my-claudecode | 27 | context7 |
| 8 | Archon | 28 | vibe-kanban |
| 9 | taste-skill | 29 | github-mcp |
| 10 | anthropics skills | 30 | playwright-mcp |
| 11 | mattpocock skills | 31 | serena |
| 12 | wshobson agents | 32 | claude-code-router |
| 13 | claude-plugins | 33 | awesome-mcp-servers |
| 14 | addyosmani skills | 34 | system-prompts-ai |
| 15 | ui-ux-pro-max | 35 | best-practice |
| 16 | awesome-claude-skills | 36 | codex-plugin-cc |
| 17 | planning-with-files | 37 | claude-hud |
| 18 | claude-mem | 38 | rtk |
| 19 | codegraph | 39 | headroom |
| 20 | graphify | 40 | caveman |

Preserve the original research context in the [discussion transcript](../transcripts/Full%20Discussion%20Transcript.html). Record an adoption decision only after demonstrating a concrete benefit for the task and verifying code access, permissions, data handling, free-tier constraints and removability.
