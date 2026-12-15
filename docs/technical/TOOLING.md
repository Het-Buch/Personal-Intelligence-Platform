# Development tooling and research inventory

The owner supplied a collection of repos and skills from videos and articles, with specific requests to use Ponytail and consider tools including code-review-graph. Select the tools that meet an actual project need. Keep the design and implementation usable with zero recurring service charges.

See the [project skill inventory](../../.agents/skills/README.md) and [development and review workflow](../planning/AGENT_WORKFLOW.md) for checked-in skill versions and review ownership.

## Tool usage plan

Use the approved local stack in [technical requirements](TECHNICAL_REQUIREMENTS.md). For review, keep one local Code Review Graph and two independent review records. Evaluate Alibaba OpenCodeReview only with a qualifying local backend. Use local release scripts, a recorded approval and cooldown, secret detection and executed checks. Candidate security tools are MobSF, ZAP and SafeLine Community for their respective deployment surfaces.

The open-and-free rule covers project software, model choices and execution services. The existing Windows machine, the owner's separate assistant sessions and the owner-managed Git remote are workspace context. They do not become app or release dependencies. Public evidence links and manual data imports remain subject to separate access and data-use terms.

## Supplied repository decisions

**Audit scope, 15 December 2026.** The 40 supplied names plus 29 other named tools from the stack discussion yield 69 entries. Related features and variants are grouped, such as GitHub hosting and release services, Anthropic frontend-design under its skill collection, and grill-me under Matt Pocock's skills. Engineering capabilities and launch checklists are outside this software tally.

**Result.** 45 eligible, 15 with open components only, 5 excluded, and 4 unverified. The original 40 contribute 22 eligible, 12 open component only, 2 excluded, and 4 unverified.

- **Eligible.** The listed source, edition, local component or instruction files have an open license and can be considered without paying for a service. This is a license and cost screen. Pin the actual version, inspect dependencies and prove local execution before adoption.
- **Open component only.** The repo contains open code, but the supplied workflow depends on a hosted or proprietary component, or an end-to-end zero-cost local path is unverified. Keep it outside the plan as supplied.
- **Excluded** and **Unverified** stay outside the build. Verify ambiguous upstreams and third-party rights before reconsideration.

Licenses were checked against upstream repository declarations or published license files. Marked scope applies only to the named component or edition. Preserve required third-party license notices. [Open Source Initiative licenses](https://opensource.org/licenses).

| # | Supplied name | Eligibility and license | Project disposition |
|---|---|---|---|
| 1 | learn-claude-code | Open component only. MIT. [Upstream](https://github.com/shareAI-lab/learn-claude-code) | **Out of build.** Use the published examples as research. Exercise only examples with an eligible local backend if needed. |
| 2 | karpathy-skills | Unverified. Unverified. [Upstream](https://github.com/multica-ai/andrej-karpathy-skills) | **Out of build.** Likely repository. No root license was verified. |
| 3 | superpowers | Eligible. MIT. [Upstream](https://github.com/obra/superpowers) | **Skip for baseline.** Individual local workflow skills qualify. |
| 4 | ponytail | Eligible. MIT. [Upstream](https://github.com/DietrichGebert/ponytail) | **Use now.** Use the pinned local instruction and review files. |
| 5 | gstack | Open component only. MIT. [Upstream](https://github.com/garrytan/gstack) | **Out of build.** Open files. The bundled host workflow stays outside the baseline. |
| 6 | ECC | Eligible. MIT. [Upstream](https://github.com/affaan-m/ECC) | **Skip for baseline.** Only independently usable, explicitly licensed files qualify. |
| 7 | oh-my-claudecode | Open component only. MIT. [Upstream](https://github.com/Yeachan-Heo/oh-my-claudecode) | **Out of build.** Open plugin code. The full workflow depends on its agent host. |
| 8 | Archon | Open component only. MIT. [Upstream](https://github.com/coleam00/Archon) | **Out of build.** Open code. A qualifying end-to-end agent setup has not been verified. |
| 9 | taste-skill | Eligible. MIT. [Upstream](https://github.com/Leonxlnx/taste-skill) | **Reference.** Local instruction files only. |
| 10 | anthropics skills | Eligible. Apache-2.0 for frontend-design. [Upstream](https://github.com/anthropics/skills/tree/main/skills/frontend-design) | **Use now.** Verified the selected skill. Other skills have their own terms. |
| 11 | mattpocock skills | Eligible. MIT. [Upstream](https://github.com/mattpocock/skills) | **Use now.** The local interview skills qualify. |
| 12 | wshobson agents | Eligible. MIT. [Upstream](https://github.com/wshobson/agents) | **Skip for baseline.** Individually reviewed instruction files qualify. |
| 13 | claude-plugins | Open component only. Apache-2.0 catalog. [Upstream](https://github.com/anthropics/claude-plugins-official) | **Out of build.** Full catalog contains separate plugins and external services. |
| 14 | addyosmani skills | Eligible. MIT. [Upstream](https://github.com/addyosmani/agent-skills) | **Reference.** Individually reviewed local instruction files qualify. |
| 15 | ui-ux-pro-max | Eligible. MIT. [Upstream](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | **Reference.** Local reference and skill code qualify. |
| 16 | awesome-claude-skills | Unverified. Unverified. [Upstream](https://github.com/ComposioHQ/awesome-claude-skills) | **Out of build.** Likely catalog. License and linked skills need verification individually. |
| 17 | planning-with-files | Eligible. MIT. [Upstream](https://github.com/OthmanAdi/planning-with-files) | **Skip for baseline.** Local instruction files qualify. |
| 18 | claude-mem | Open component only. Apache-2.0 repository root. [Upstream](https://github.com/thedotmack/claude-mem) | **Out of build.** The agent host, optional services and component terms need separate checks. Shared project documents cover current memory. |
| 19 | codegraph | Eligible. MIT. [Upstream](https://github.com/colbymchenry/codegraph) | **Skip for baseline.** Local graph is an alternative only if the selected graph misses a required use. |
| 20 | graphify | Eligible. Apache-2.0. [Upstream](https://github.com/Graphify-Labs/graphify) | **Skip for baseline.** Local code-only AST mode qualifies. Semantic extraction needs its own eligible backend. The shared structural index comes first. |
| 21 | repomix | Eligible. MIT. [Upstream](https://github.com/yamadashy/repomix) | **Conditional.** Local snapshot tool. Use an allowlist for any approved export. |
| 22 | agentmemory | Eligible. Apache-2.0. [Upstream](https://github.com/rohitg00/agentmemory) | **Skip for baseline.** Local software only. Shared project documents cover current memory. |
| 23 | beads | Eligible. MIT. [Upstream](https://github.com/gastownhall/beads) | **Skip for baseline.** Local tracker. Existing task register covers current work. |
| 24 | multica | Excluded. Custom Multica License. [Upstream](https://github.com/multica-ai/multica/blob/main/LICENSE) | **Out of build.** Additional use restrictions disqualify the current terms. |
| 25 | firecrawl | Open component only. AGPL-3.0 core. [Upstream](https://github.com/firecrawl/firecrawl) | **Out of build.** Hosted service excluded. Keep the self-hosted option out until its exact mode and external dependencies are verified. |
| 26 | cc-switch | Eligible. MIT. [Upstream](https://github.com/farion1231/cc-switch) | **Skip for baseline.** Local configuration tool. The tools it configures require separate checks. |
| 27 | context7 | Open component only. MIT client and server code. [Upstream](https://github.com/upstash/context7/blob/master/docs/api-guide.mdx) | **Out of build.** Documentation retrieval uses the provider backend. Use primary docs directly. |
| 28 | vibe-kanban | Open component only. Apache-2.0. [Upstream](https://github.com/BloopAI/vibe-kanban) | **Out of build.** Open code. A qualifying end-to-end runner has not been verified. |
| 29 | github-mcp | Open component only. MIT connector. [Upstream](https://github.com/github/github-mcp-server) | **Out of build.** Connector is open. GitHub API depends on the hosted or commercial platform. |
| 30 | playwright-mcp | Eligible. Apache-2.0. [Upstream](https://github.com/microsoft/playwright-mcp) | **Conditional.** Local browser automation against authorised surfaces. |
| 31 | serena | Eligible. GPL-3.0-or-later and MIT. [Upstream](https://github.com/oraios/serena/blob/main/LICENSE) | **Conditional.** Local symbol navigation, if needed after the graph pilot. |
| 32 | claude-code-router | Open component only. MIT router. [Upstream](https://github.com/musistudio/claude-code-router) | **Out of build.** Open router code. Its named agent host stays outside the project stack. |
| 33 | awesome-mcp-servers | Eligible. MIT catalog. [Upstream](https://github.com/punkpeye/awesome-mcp-servers) | **Reference.** Catalog qualifies as a reference. Individual servers need separate checks. |
| 34 | system-prompts-ai | Excluded. GPL-3.0 repository label. [Upstream](https://github.com/x1xhlol/system-prompts-and-models-of-ai-tools) | **Out of build.** Third-party prompts have unresolved reuse rights. Use project-owned prompts. |
| 35 | best-practice | Unverified. Unverified | **Out of build.** The supplied name can match several repositories. |
| 36 | codex-plugin-cc | Unverified. Unverified | **Out of build.** The exact repository was not established. |
| 37 | claude-hud | Open component only. MIT plugin. [Upstream](https://github.com/jarrodwatts/claude-hud) | **Out of build.** Open display plugin. It requires the proprietary assistant host. |
| 38 | rtk | Eligible. Apache-2.0. [Upstream](https://github.com/rtk-ai/rtk) | **Conditional.** Local CLI. Measure terminal overhead before considering it. |
| 39 | headroom | Eligible. Apache-2.0. [Upstream](https://github.com/headroomlabs-ai/headroom) | **Conditional.** Local processing components only. Any model or service needs a separate check. |
| 40 | caveman | Eligible. Apache-2.0. [Upstream](https://github.com/JuliusBrussee/caveman) | **Skip for baseline.** Local instruction files qualify. Ponytail already serves this project. |

## Additional named stack tools

| # | Tool | Eligibility and license | Project disposition |
|---|---|---|---|
| 41 | MobSF | Eligible. GPL-3.0. [Upstream](https://github.com/MobSF/Mobile-Security-Framework-MobSF) | Local checks for an owned packaged mobile app if one ships. |
| 42 | OWASP ZAP | Eligible. Apache-2.0. [Upstream](https://github.com/zaproxy/zaproxy) | Local defensive checks of the owned web app. |
| 43 | SafeLine WAF | Eligible. GPL-3.0 community edition. [Upstream](https://github.com/chaitin/SafeLine) | Self-hosted community edition if an internet-facing deployment needs it. |
| 44 | PostgreSQL | Eligible. PostgreSQL License. [Upstream](https://github.com/postgres/postgres/blob/master/COPYRIGHT) | Local source of truth, transactions, indexes and row-level security. |
| 45 | Kafka | Eligible. Apache-2.0. [Upstream](https://github.com/apache/kafka/blob/trunk/LICENSE) | Local or self-hosted. Bring in only for a demonstrated event-stream need. |
| 46 | LangGraph | Eligible. MIT for the library. [Upstream](https://github.com/langchain-ai/langgraph) | Local library and verified PostgreSQL persistence packages. Hosted platform excluded. |
| 47 | pgvector | Eligible. PostgreSQL License. [Upstream](https://github.com/pgvector/pgvector/blob/master/LICENSE) | Local vectors if structured retrieval tests show a gap. Check the embedding model separately. |
| 48 | FastAPI | Eligible. MIT. [Upstream](https://github.com/fastapi/fastapi/blob/master/LICENSE) | Proposed local API. |
| 49 | Redis | Eligible. AGPL-3.0 option from Redis 8. [Upstream](https://redis.io/legal/licenses/) | Pick the open license and a supported release. Cloud and source-available-only versions excluded. |
| 50 | Celery | Eligible. BSD-3-Clause. [Upstream](https://github.com/celery/celery/blob/main/LICENSE) | Local Linux worker if concurrency or recovery justifies a broker. |
| 51 | Tenacity | Eligible. Apache-2.0. [Upstream](https://github.com/jd/tenacity) | Local adapter retry library. |
| 52 | LiteLLM | Eligible. MIT core. [Upstream](https://github.com/BerriAI/litellm/blob/main/LICENSE) | Local core with eligible local models. Paid providers and enterprise features excluded. |
| 53 | Pydantic | Eligible. MIT. [Upstream](https://github.com/pydantic/pydantic) | Local schema validation. |
| 54 | E2B | Open component only. Apache-2.0 code. [Upstream](https://e2b.dev/open-source) | Hosted service excluded. A suitable self-host installation on existing hardware has not been verified. |
| 55 | Langfuse | Eligible. MIT self-hosted core. [Upstream](https://langfuse.com/faq/all/self-hosting-langfuse) | Local structured traces first. Optional self-hosted tracing core only. |
| 56 | GitHub hosting, Actions and push protection | Excluded. Hosted platform features. [Upstream](https://docs.github.com/en/code-security/concepts/secret-security/push-protection) | Existing remote is owner-managed. Use local Git, regression and secret checks, and release approval as project dependencies. |
| 57 | promptfoo | Eligible. MIT CLI. [Upstream](https://github.com/promptfoo/promptfoo) | Local evals with fixtures or an eligible local model. |
| 58 | Docker | Eligible. Apache-2.0 engine components. [Upstream](https://github.com/moby/moby/blob/master/LICENSE) | Use the open engine on Linux if containers are needed. Docker Desktop and hosted services excluded. |
| 59 | Railway | Excluded. Hosted platform. [Upstream](https://docs.railway.com/pricing/free-plan) | Free quota does not satisfy the open-source rule. Use the local runner. |
| 60 | find-skills | Eligible. MIT. [Upstream](https://github.com/vercel-labs/skills) | Pinned local skill with project-scoped installation and owner approval. |
| 61 | agent-browser | Eligible. Apache-2.0. [Upstream](https://github.com/vercel-labs/agent-browser/blob/main/LICENSE) | Use a local browser runtime when needed. Hosted options excluded. |
| 62 | Alibaba OpenCodeReview | Open component only. Apache-2.0. [Upstream](https://github.com/alibaba/open-code-review/blob/main/LICENSE) | Keep outside the build until a local backend passes the end-to-end check on synthetic fixtures at zero cost. |
| 63 | Code Review Graph | Eligible. MIT. [Upstream](https://github.com/tirth8205/code-review-graph/blob/main/LICENSE) | Pinned local query skill. Install the CLI and verify the shared index on the first application diff. |
| 64 | Python | Eligible. PSF License. [Upstream](https://github.com/python/cpython/blob/main/LICENSE) | Use the project-local virtual environment. |
| 65 | pytest | Eligible. MIT. [Upstream](https://github.com/pytest-dev/pytest/blob/main/LICENSE) | Unit, integration and recovery verification. |
| 66 | Playwright | Eligible. Apache-2.0. [Upstream](https://github.com/microsoft/playwright/blob/main/LICENSE) | Local browser tests, using an eligible browser build. |
| 67 | Chroma | Eligible. Apache-2.0. [Upstream](https://github.com/chroma-core/chroma/blob/main/LICENSE) | Local alternative to pgvector only if retrieval results warrant it. |
| 68 | yfinance | Open component only. Apache-2.0 client. [Upstream](https://github.com/ranaroussi/yfinance/blob/main/LICENSE.txt) | The client license gives no right to automate Yahoo Finance data access. Use permitted file imports. |
| 69 | Figma | Excluded. Proprietary hosted editor. [Upstream](https://help.figma.com/hc/en-us/articles/13838684089751-Starter-plan-overview) | Free plan does not qualify. Use the local wireframe. |

The [private discussion transcript](../transcripts/Full%20Discussion%20Transcript.html) preserves the original research context. The [production requirements](../product/PRD.md#launch-requirements) document the capabilities the chosen stack must deliver.
