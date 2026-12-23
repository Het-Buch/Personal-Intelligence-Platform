# Development tooling and research inventory

The owner supplied a collection of repos and skills from videos and articles, with specific requests to use Ponytail and consider tools including code-review-graph. Select the tools that meet an actual project need. Keep the design and implementation usable with zero recurring service charges.

See the [project skill inventory](../../.agents/skills/README.md) and [development and review workflow](../planning/AGENT_WORKFLOW.md) for checked-in skill versions and review ownership.

## Tool usage plan

Use the proposed local stack in [technical requirements](TECHNICAL_REQUIREMENTS.md). For review, keep one local Code Review Graph and two independent review records. Evaluate Alibaba OpenCodeReview only with a qualifying local backend. Use local release scripts, a recorded approval and cooldown, secret detection and executed checks. Once configured within the free allowance, GitHub Actions must run the same tests and security checks after each push. Candidate security tools are MobSF, ZAP and SafeLine Community for their respective deployment surfaces.

The open-and-free rule covers project software, model choices and execution services. [D-042](../architecture/DECISIONS.md) lists the permitted free services, including GitHub Actions for checks, owner email for alerts and the owner's Figma Education plan for design. Figma and FigJam use synthetic examples and approved public content only. Public evidence links and manual data imports remain subject to separate access and data-use terms.

## Supplied repository decisions

**Audit scope, 15 December 2026.** The 40 supplied names plus 29 other named tools from the stack discussion yield 69 entries. The merge added rows 70 to 104 for app tools from the full system stack, for 104 entries. Related features and variants are grouped, such as GitHub hosting and release services, Anthropic frontend-design under its skill collection, and grill-me under Matt Pocock's skills. Engineering capabilities and launch checklists are outside this software tally.

**Current classification for rows 1–104.** 78 eligible, 15 with open components only, 2 allowed exceptions, 5 excluded, and 4 unverified. The original 40 contribute 22 eligible, 12 open component only, 2 excluded, and 4 unverified.

- **Eligible.** The listed source, edition, local component or instruction files have an open license and can be considered without paying for a service. This is a license and cost screen. Pin the actual version, inspect dependencies and prove local execution before adoption.
- **Open component only.** The repo contains open code, but the supplied workflow depends on a hosted or proprietary component, or an end-to-end zero-cost local path is unverified. Keep it outside the plan as supplied.
- **Allowed exception.** A closed but free service the owner already uses, named in [D-042](../architecture/DECISIONS.md). It covers cost and license only.
- **Excluded** and **Unverified** stay outside the build. Verify ambiguous upstreams and third-party rights before reconsideration.

Licenses were checked against upstream repository declarations or published license files. Marked scope applies only to the named component or edition. Preserve required third-party license notices. [Open Source Initiative licenses](https://opensource.org/licenses).

| # | Supplied name | Eligibility and license | Project disposition |
|---|---|---|---|
| 1 | learn-claude-code | Open component only. MIT. [Upstream](https://github.com/shareAI-lab/learn-claude-code) | **Out of build.** Use the published examples as research. Exercise only examples with an eligible local backend if needed. |
| 2 | karpathy-skills | Unverified for adoption. MIT is declared in the [README](https://github.com/multica-ai/andrej-karpathy-skills#license) and [skill metadata](https://github.com/multica-ai/andrej-karpathy-skills/blob/main/skills/karpathy-guidelines/SKILL.md). No root licence file was verified. | Inspiration only for the [code-quality rules](../../AGENTS.md#code-quality). No dependency or installation. |
| 3 | superpowers | Eligible. MIT. [Upstream](https://github.com/obra/superpowers) | **Skip for baseline.** Individual local workflow skills qualify. |
| 4 | ponytail | Eligible. MIT. [Upstream](https://github.com/DietrichGebert/ponytail) | **Use now.** Use the pinned instruction, caller review and audit skills. [Pre-push use](../planning/AGENT_WORKFLOW.md#before-every-github-push). |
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
| 18 | claude-mem | Open component only. Apache-2.0 repository root. [Upstream](https://github.com/thedotmack/claude-mem) | **Development sessions only.** Installed on 15 December 2026 at the owner's request for one workspace, pinned at 17.2.6 with analytics, auto-update and image capture off. Not an app or release dependency. Shared project documents stay the source of truth. |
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
| 43 | SafeLine WAF | Eligible. [Upstream source](https://github.com/chaitin/SafeLine) lists GPL-3.0. | Source screen only. Verify the exact distribution, dependencies, outbound calls and hardware before any public deployment. |
| 44 | PostgreSQL | Eligible. PostgreSQL License. [Upstream](https://github.com/postgres/postgres/blob/master/COPYRIGHT) | Local source of truth, transactions, indexes and row-level security. |
| 45 | Kafka | Eligible. Apache-2.0. [Upstream](https://github.com/apache/kafka/blob/trunk/LICENSE) | Local or self-hosted. Bring in only for a demonstrated event-stream need. |
| 46 | LangGraph | Eligible. MIT for the library. [Upstream](https://github.com/langchain-ai/langgraph) | Local library and verified PostgreSQL persistence packages. Hosted platform excluded. |
| 47 | pgvector | Eligible. PostgreSQL License. [Upstream](https://github.com/pgvector/pgvector/blob/master/LICENSE) | Local vectors if structured retrieval tests show a gap. Check the embedding model separately. |
| 48 | FastAPI | Eligible. MIT. [Upstream](https://github.com/fastapi/fastapi/blob/master/LICENSE) | Proposed local API. |
| 49 | Redis | Eligible. AGPL-3.0 option from Redis 8. [Upstream](https://redis.io/legal/licenses/) | Pick the open license and a supported release. Cloud and source-available-only versions excluded. |
| 50 | Celery | Eligible. BSD-3-Clause. [Upstream](https://github.com/celery/celery/blob/main/LICENSE) | Local Linux worker if concurrency or recovery justifies a broker. |
| 51 | Tenacity | Eligible. Apache-2.0. [Upstream](https://github.com/jd/tenacity) | Local adapter retry library. |
| 52 | LiteLLM | Eligible. MIT core. [Upstream](https://github.com/BerriAI/litellm/blob/main/LICENSE) | Local core with eligible local models. Paid providers and enterprise features excluded. |
| 53 | Pydantic | Eligible. MIT. [Reviewed release 2.14.4](https://pypi.org/project/pydantic/2.14.4/) | Phase 1. Strict API request and response schemas. Verify the pinned `pydantic-core` wheel and dependencies at bootstrap. |
| 54 | E2B | Open component only. Apache-2.0 code. [Upstream](https://e2b.dev/open-source) | Hosted service excluded. A suitable self-host installation on existing hardware has not been verified. |
| 55 | Langfuse | Eligible. MIT self-hosted core. [Upstream](https://langfuse.com/faq/all/self-hosting-langfuse) | Local structured traces first. Optional self-hosted tracing core only. |
| 56 | GitHub hosting, Actions and push protection | Allowed exception. Closed but free hosted features. [Upstream](https://docs.github.com/en/billing/concepts/product-billing/github-actions) | **Exception under D-042.** Store the code and run tests and security checks in Actions. Actions are free on public repositories. On private ones, runs stop at the included quota when no payment method is on file. Push protection helps while the repository is public. Local checks and gitleaks remain the fallback. |
| 57 | promptfoo | Eligible. MIT CLI. [Upstream](https://github.com/promptfoo/promptfoo) | Local evals with fixtures or an eligible local model. |
| 58 | Docker Engine | Eligible. Apache-2.0 [Moby engine](https://github.com/moby/moby/blob/master/LICENSE). | Phase 4 Linux engine in WSL. Review the actual distribution and images. Docker Desktop and hosted services excluded. |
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
| 69 | Figma and FigJam | Allowed exception. Proprietary design tools on the owner's free Education plan. [Figma for Education](https://www.figma.com/education/) | **Allowed under D-042** for app screens, web and portfolio design, and system diagrams. Use synthetic examples and approved public content only. Repository documents remain the reviewed source of truth. |

## App stack tools

Rows 70 to 104 are the tools in the [full system stack](SYSTEM_STACK.md) that the earlier rows do not cover. They pass the same license and cost screen.

| # | Tool | Eligibility and license | Project disposition |
|---|---|---|---|
| 70 | Next.js | Eligible. MIT. [Upstream](https://github.com/vercel/next.js) | App framework for the private PWA, self-hosted. Hosted platforms excluded. |
| 71 | React | Eligible. MIT. [Upstream](https://github.com/facebook/react) | Screen components. |
| 72 | TypeScript | Eligible. Apache-2.0. [Upstream](https://github.com/microsoft/TypeScript) | Typed app code. |
| 73 | Tailwind CSS | Eligible. MIT. [Upstream](https://github.com/tailwindlabs/tailwindcss) | Styling. Paid add-ons excluded. |
| 74 | shadcn/ui | Eligible. MIT. [Upstream](https://github.com/shadcn-ui/ui) | Component code copied into the app. |
| 75 | Lucide | Eligible. ISC. [Upstream](https://github.com/lucide-icons/lucide) | Icons. |
| 76 | Motion | Eligible. MIT. [Upstream](https://github.com/motiondivision/motion) | Light animations. Paid add-ons excluded. |
| 77 | TanStack Query and Table | Eligible. MIT. [Upstream](https://github.com/TanStack/query) | Data loading and tables. |
| 78 | React Hook Form | Eligible. MIT. [Upstream](https://github.com/react-hook-form/react-hook-form) | Forms. |
| 79 | Zod | Eligible. MIT. [Upstream](https://github.com/colinhacks/zod) | Form and API validation in the app. |
| 80 | Lightweight Charts | Eligible. Apache-2.0. [Upstream](https://github.com/tradingview/lightweight-charts) | Price charts. Keep the TradingView attribution notice. |
| 81 | Apache ECharts | Eligible. Apache-2.0. [Upstream](https://github.com/apache/echarts) | Portfolio and spending charts. |
| 82 | SQLAlchemy | Eligible. MIT. [Upstream](https://github.com/sqlalchemy/sqlalchemy) | Database access. |
| 83 | Alembic | Eligible. MIT. [Upstream](https://github.com/sqlalchemy/alembic) | Database migrations. |
| 84 | pandas | Eligible. BSD-3-Clause. [Upstream](https://github.com/pandas-dev/pandas) | Price and statement data. |
| 85 | NumPy | Eligible. BSD-3-Clause. [Upstream](https://github.com/numpy/numpy) | Numeric arrays. |
| 86 | SciPy | Eligible. BSD-3-Clause. [Upstream](https://github.com/scipy/scipy) | Statistics. |
| 87 | TA-Lib | Eligible. BSD-3-Clause library and BSD-2-Clause Python wrapper. [Upstream](https://github.com/TA-Lib/ta-lib-python) | RSI, MACD and other indicators. |
| 88 | VectorBT | Excluded. Apache-2.0 with the Commons Clause, which removes the right to sell. [Upstream](https://github.com/polakowo/vectorbt/blob/master/LICENSE.md) | **Out of build.** Use an eligible backtester below. |
| 89 | backtesting.py | Eligible. AGPL-3.0. [Upstream](https://github.com/kernc/backtesting.py) | Backtesting candidate for phase 4, run locally. |
| 90 | backtrader | Eligible. GPL-3.0. [Upstream](https://github.com/mementum/backtrader) | Backtesting candidate for phase 4. Check maintenance before choosing. |
| 91 | PyPortfolioOpt | Eligible. MIT. [Upstream](https://github.com/robertmartin8/PyPortfolioOpt) | Comparing how money is spread. |
| 92 | pdfplumber | Eligible. MIT. [Upstream](https://github.com/jsvine/pdfplumber) | Reading PDF statements. |
| 93 | openpyxl | Eligible. MIT. [Upstream](https://foss.heptapod.net/openpyxl/openpyxl) | Reading Excel statements. |
| 94 | OpenTelemetry | Eligible. Apache-2.0. [Upstream](https://github.com/open-telemetry/opentelemetry-python) | Traces for every model and tool call. |
| 95 | Prometheus | Eligible. Apache-2.0. [Upstream](https://github.com/prometheus/prometheus) | Metrics. |
| 96 | Grafana | Eligible. AGPL-3.0 open-source edition. [Upstream](https://github.com/grafana/grafana) | Local dashboards. Grafana Cloud excluded. |
| 97 | axe-core | Eligible. MPL-2.0. [Upstream](https://github.com/dequelabs/axe-core) | Accessibility checks. |
| 98 | k6 | Eligible. AGPL-3.0. [Upstream](https://github.com/grafana/k6) | Local load tests. Hosted k6 Cloud excluded. |
| 99 | gitleaks | Eligible. MIT. [Upstream](https://github.com/gitleaks/gitleaks) | Secret detection before each commit and push. |
| 100 | pre-commit | Eligible. MIT. [Upstream](https://github.com/pre-commit/pre-commit) | Runs the checks before each commit. |
| 101 | Ollama | Eligible. MIT runtime. [Upstream](https://github.com/ollama/ollama) | Local model runtime. Check each model's weight licence separately. |
| 102 | Node.js and npm | Eligible. MIT and Artistic-2.0. [Upstream](https://github.com/nodejs/node) | App build tools. Update npm before relying on its release cooldown. |
| 103 | pip | Eligible. MIT. [Changelog](https://pip.pypa.io/en/stable/news/) | Phase 1 needs pip 26.1 or later in `venv/` for a relative seven-day upload cutoff. |
| 104 | Web Push | Excluded. Delivery runs through closed browser push services. [Upstream](https://developer.mozilla.org/en-US/docs/Web/API/Push_API) | **Out of build.** Use email to the owner and in-app alerts. |

### Additional foundation dependencies

Rows 105–115 extend the historical inventory. This is the 16 December 2026 licence and age screen. The library research checked Windows and Python 3.13. It does not establish compatibility with the Phase 1 CPython 3.14 target. Verify exact wheel tags, provenance, hashes, bundled libraries, transitive licences and actual operation before installation.

| # | Component and reviewed release | Licence and source | Phase and adoption gate |
|---|---|---|---|
| 105 | psycopg and psycopg-binary 3.3.10, 8 Dec 2026 | Eligible. LGPL-3.0-only. [Driver](https://pypi.org/project/psycopg/3.3.10/) · [Binary](https://pypi.org/project/psycopg-binary/3.3.10/) | 1. Check bundled libpq and cryptographic library patches, scoped transactions and pool reuse. |
| 106 | Uvicorn 0.57.0, 14 Dec 2026 | Eligible. BSD-3-Clause. [Server](https://pypi.org/project/uvicorn/0.57.0/) | 1. Too new until 21 Dec at the upload time. Verify earlier eligible release or wait. Prove loopback binding. |
| 107 | keyring 25.7.0, 16 Nov 2025 and pywin32-ctypes 0.2.3, 14 Aug 2024 | Eligible. [MIT](https://pypi.org/project/keyring/25.7.0/) and [BSD-3-Clause](https://pypi.org/project/pywin32-ctypes/0.2.3/) | 1. Require Windows Credential Manager backend, deny plaintext fallback. Prove the runner uses the intended Windows identity. |
| 108 | argon2-cffi 25.1.0, 3 Jun 2025 and argon2-cffi-bindings 26.2.0, 13 Nov 2026 | Eligible. MIT [package](https://pypi.org/project/argon2-cffi/25.1.0/) and [bindings](https://pypi.org/project/argon2-cffi-bindings/26.2.0/) | 1. Check native wheels, bundled code, Argon2id calibration and verification limits. |
| 109 | PyOTP 2.12.5, 10 Dec 2026 | Eligible. MIT. [Package](https://pypi.org/project/pyotp/2.12.5/) | 1. Too new until 17 Dec at the upload time. Prefer an eligible maintained release. Verify RFC 6238 vectors, expiry and replay. |
| 110 | Docker Compose | Eligible. Apache-2.0. [Upstream](https://github.com/docker/compose) | 4. Pair with row 58 and reviewed image digests. Verify recovery with services restarted separately. |
| 111 | WSL | Open component only. MIT [core](https://github.com/microsoft/WSL). Closed Windows drivers rely on the existing Windows exception. | 4. Reported removed. Confirm owner choice and resources before any reinstall. |
| 112 | Podman | Eligible. Apache-2.0. [Upstream](https://github.com/podman-container-tools/podman) | 4. Alternative Linux container engine. Test with a supported machine backend only if chosen instead of row 58. |
| 113 | Windows 11 | Allowed exception. Already owned, closed OS under [D-042](../architecture/DECISIONS.md). | 1. Covers the existing OS and built-in facilities only. Recheck disk encryption and account separation. |
| 114 | Owner email | Allowed exception. Existing free account under [D-042](../architecture/DECISIONS.md). | 2. Redacted outbound owner alerts only. No inbox access or arbitrary recipients. Check authentication, limits and revocation. |
| 115 | age | Eligible. BSD-3-Clause. [Upstream](https://github.com/FiloSottile/age) | 1. Verify signed distribution or trusted hashes, recipient key custody and offline restore before private use. |

**Phase 1 bootstrap.** The existing `venv/` has pip 25.3. The [pip changelog](https://pip.pypa.io/en/stable/news/) distinguishes the absolute cutoff in 26.0 from duration support in **26.1 or later**. Use `--uploaded-prior-to P7D`. [26.3](https://pypi.org/project/pip/26.3/) was released 2 November 2026 and passes the age screen. Version 26.3.1 from 10 December remains inside the window on 16 December. Manually verify the bootstrap wheel timestamp and trusted hash before upgrading the project environment. Require full seven-day elapsed time per artifact including transitive dependencies. A missing timestamp blocks that candidate. Never assume a locked file or installed pip enforces age automatically.

### Testing tool eligibility

Metadata checked on 21 December 2026 under [D-042](../architecture/DECISIONS.md). The listed releases are open-source candidates for free use and pass the seven-day age screen for the reviewed top-level wheels. PyPI lists Python 3.14 support for these releases. Before adoption, verify publisher provenance, hashes, exact Windows and CI wheels, transitive licence and age, and a synthetic run. Record the dependency pins after qualification. Keep hosted reporting and paid services out of the workflow.

| # | Tool and reviewed release | Licence and source | Phase and adoption gate |
|---|---|---|---|
| 116 | Hypothesis 6.173.2, 11 Dec 2026 | MPL-2.0. [Package](https://pypi.org/project/hypothesis/6.173.2/) | 1. Local pytest properties for money, policy and replay. Confirm the exact Windows x64 wheel, retained replay evidence and reproducibility in Actions. |
| 117 | Pandera 0.36.0, 10 Nov 2026 | MIT. [Package](https://pypi.org/project/pandera/0.36.0/) | Evaluate in Phase 1 on synthetic tabular files. Check useful row and column errors, selected back-end wheels and memory. Retain the bounded parser and explicit validators if it fails qualification. |
| 118 | Schemathesis 4.35.3, 9 Dec 2026 | MIT. [Package](https://pypi.org/project/schemathesis/4.35.3/) | Evaluate in Phase 1 against the isolated OpenAPI app. Check schema coverage, bounded runtime and deterministic case replay. Keep generated OpenAPI checks with the existing test runner if this candidate fails. |
| 119 | pip-audit 2.10.1, 10 Jun 2026 | Apache-2.0. [Package and licence](https://pypi.org/project/pip-audit/2.10.1/) | 1. Scan the pinned Python dependency set locally and in Actions. Confirm reproducible scope and free public advisory lookups limited to public package names and versions. |
| 120 | Bandit 1.9.4, 25 Feb 2026 | Apache-2.0. [Package](https://pypi.org/project/bandit/1.9.4/) | Evaluate in Phase 1 for static Python security checks. Qualify the source scope and actionable findings, then run the approved ruleset locally and in Actions. |

Cloudflare's [read-only source review guidance](https://github.com/cloudflare/security-audit-skill/blob/ff8913ca900023b4b50b7d0db54fb9c321d7d29f/skills/security-audit/DIFF-REVIEW.md#inside-an-existing-reviewer) is pinned at `ff8913ca900023b4b50b7d0db54fb9c321d7d29f`. [MIT licence](https://github.com/cloudflare/security-audit-skill/blob/ff8913ca900023b4b50b7d0db54fb9c321d7d29f/LICENSE). Apply the guidance inside the existing local review workflow under D-042. It adds no runtime or CI dependency and uses the project's existing security checks.

The [private discussion transcript](../transcripts/Full%20Discussion%20Transcript.html) preserves the original research context. The [production requirements](../product/PRD.md#launch-requirements) document the capabilities the chosen stack must deliver.
