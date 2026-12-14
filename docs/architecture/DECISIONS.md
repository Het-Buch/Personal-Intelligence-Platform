# Decision register

Record the decision, status, rationale, and evidence here. When a decision changes, add a dated entry that supersedes it. Accepted items below reflect owner direction. Proposed items are the working design and require validation before a hard dependency is introduced.

| ID | Status | Decision and consequence |
|---|---|---|
| D-001 | Accepted | Design for **₹0/month recurring service charges** using the existing laptop and free options. Paid activations, overages and dependencies require owner approval. |
| D-002 | Accepted | Finish product requirements and system design before application UI or implementation. Place deliverables and run artifacts in the dedicated project folders. |
| D-003 | Accepted | The agent recommends. The owner executes trades and IPO applications. “Manager approval” in the research notes was an example and does not change this rule. |
| D-004 | Accepted | Separate controller, builder, independent reviewer, and executed verification. An implementation can ship after its required evidence and review are recorded. |
| D-005 | Accepted | Include the agreed personal modules. Mutual funds and the public professional portfolio are later phases. |
| D-006 | Accepted | Adopt the strict Moctale gate for movie recommendations and bucket-list eligibility. Perfection plus Go For It must exceed 80% and fit the owner's taste. |
| D-007 | Proposed | Start with a local end-of-day Indian equity workflow and permitted imports, then expenses, then movies. Validate the first vertical slice against the full product requirements. |
| D-008 | Proposed | Use a modular application with one PostgreSQL source of truth. Add a dedicated queue, broker, worker or external service when workload and recovery tests demonstrate a benefit within the budget. |
| D-009 | Proposed | Begin with authorised structured and text retrieval. Evaluate pgvector before adding a separate vector store. Chroma remains a candidate if retrieval tests justify its extra lifecycle. |
| D-010 | Proposed | Keep raw statements and media local. Trial a free remote public-data fetch only if permitted, useful while the laptop is off, and subject to a hard quota with a local fallback. |
| D-011 | Accepted | Keep Python development in the project-local venv/. Verify interpreter and dependency compatibility before pinning versions. |
| D-012 | Open | Confirm backup and retention policies, price freshness cutoffs, risk and allocation limits, media destinations, global alert rules, and exact provider access. |
| D-013 | Open | Decide whether new ETF opportunities are eligible, and whether cinema uses the same strict movie gate in all contexts. |
| D-014 | Open | Choose release controls and tools after a repository and workload exist. Research examples include release cooldown, approved scripts, GitHub push protection, MobSF, OWASP ZAP, SafeLine WAF, and additional review agents. |
| D-015 | Accepted | Apply Ponytail to design and implementation choices. Use the smallest complete approach, with strong boundary, safety and verification requirements. |
| D-016 | Proposed | Evaluate code-review-graph on the first real application diff. Verify it adds useful review context without exposing local private data or changing unrelated setup. |
| D-017 | Accepted | Critical disagreement is mandatory. Neither the owner nor any agent is presumed correct. Challenge consequential assumptions with evidence, an alternative and an explicit verification condition. Independent review and executed evidence remain required. |
| D-018 | Accepted | Version the documentation, code, API contracts, schema migrations, decision rules, prompts, and release evidence. |
| D-019 | Accepted | 14 December 2026. The investment workflow requires no Angel One account or broker credentials. Holdings and fills come from owner entry or permitted imports. The owner continues to execute trades. |
| D-020 | Accepted | 14 December 2026. Equity decisions use entry ranges and evidence-based holding windows with explicit review or exit conditions. Include feature engineering with MACD and RSI. The individual decision rules and their performance require validation. |
| D-021 | Proposed | 14 December 2026. Use permitted end-of-day files as the zero-cost price path. `yfinance` is the candidate for automated collection. Yahoo's India terms require prior permission for automated collection. Enable the adapter only when permission and coverage for the intended use are verified. See [provider acceptance](../technical/TECHNICAL_REQUIREMENTS.md#provider-acceptance). |
| D-022 | Accepted | 14 December 2026. Every movie recommendation includes its verified release year and official runtime for the recommended version, a direct Moctale title link, and a genuine high-resolution wallpaper with a source link. Use sources independent of TMDB for metadata and artwork. Keep the strict Moctale gate in D-006. |
| D-023 | Accepted | 14 December 2026. Save the title the owner finalises. Learn from passed-over options and voluntary post-watch feedback without requiring an explanation for each pass. Keep inferred preferences correctable and private. |
| D-024 | Proposed | 14 December 2026. Start with a 1920 × 1080 native-pixel desktop wallpaper minimum. Withhold incomplete movie cards and keep their candidates available for verification. Use a source link when the terms allow page linking only. Validate coverage before making an artwork provider a dependency. |
| D-025 | Accepted | 14 December 2026. The owner imports downloaded movies and shows from an explicitly chosen local folder using names only, or pastes a list. Discover new names automatically and let the owner correct recognised titles and years before saving. Include optional quick marks and a post-watch score out of 10 with optional comments. Saved feedback applies to the next recommendations. |
| D-026 | Proposed | 14 December 2026. Deliver the usable local Entertainment screen with its Phase 5 workflow. Phase 7 hardens the private app across modules. Start automatic discovery with scheduled local scans and startup catch-up through the existing runner. Revisit the scan mechanism if measured lag or cost prevents acceptable use. |
| D-027 | Accepted | 14 December 2026. Keep tool-specific project folders for Claude Code and Codex with shared project rules. Use the same local Code Review Graph for code structure once the application pilot has a graph. Either tool can refresh it in turn. Keep Codex and Claude review findings independent. See the [agent workflow](../planning/AGENT_WORKFLOW.md). |
| D-028 | Proposed | 14 December 2026. Use the selected skills and native two-agent workflow for the baseline. Preserve all 40 research entries with a use, reference, skip or conditional decision. Require evidence for conditional adoption within the zero-cost and privacy constraints. See the [tooling inventory](../technical/TOOLING.md#supplied-repository-decisions). |

See [technical requirements](../technical/TECHNICAL_REQUIREMENTS.md) for candidate evaluation criteria and [tasks](../planning/TASKS.md) for the current work queue.
