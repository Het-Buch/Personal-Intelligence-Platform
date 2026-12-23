# Project skill inventory

Codex discovers skills in `.agents/skills/`. Claude Code discovers skills in `.claude/skills/`. Either can read the other folder's applicable instructions directly. Each skill has one checked-in copy. [Codex skill locations](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills). [Claude Code skill locations](https://code.claude.com/docs/en/skills#where-skills-live).

| Skill | Project copy | Upstream revision |
|---|---|---|
| Ponytail | [ponytail](../../.claude/skills/ponytail/SKILL.md) | [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail/tree/5cc61361772831d090f2f4c37129580d3be692ff) |
| Ponytail review | [ponytail-review](../../.claude/skills/ponytail-review/SKILL.md) | [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail/tree/5cc61361772831d090f2f4c37129580d3be692ff) |
| Ponytail audit | [ponytail-audit](../../.claude/skills/ponytail-audit/SKILL.md) | [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail/tree/5cc61361772831d090f2f4c37129580d3be692ff) |
| Cloudflare defensive review | [Pre-push workflow](../../docs/planning/AGENT_WORKFLOW.md#before-every-github-push) | [Cloudflare security-audit skill](https://github.com/cloudflare/security-audit-skill/blob/ff8913ca900023b4b50b7d0db54fb9c321d7d29f/skills/security-audit/DIFF-REVIEW.md#inside-an-existing-reviewer) |
| Frontend design | [frontend-design](../../.claude/skills/frontend-design/SKILL.md) | [anthropics/skills](https://github.com/anthropics/skills/tree/c82f95bc9d46711013adb11f692bcd915f559ce0) |
| Skill discovery | [find-skills](../../.claude/skills/find-skills/SKILL.md) with project-local, interactive installation guidance | [vercel-labs/skills](https://github.com/vercel-labs/skills/tree/5a6667828c196eb777dd1dc55189464b6f08a333) |
| Design interview | [grill-me](../../.claude/skills/grill-me/SKILL.md) and [grilling](../../.claude/skills/grilling/SKILL.md) | [mattpocock/skills](https://github.com/mattpocock/skills/tree/dc4eb4d7e5e8c7a6720fb10d7823984ad11b49bf) |
| Browser automation guidance | [agent-browser](../../.claude/skills/agent-browser/SKILL.md) | [vercel-labs/agent-browser](https://github.com/vercel-labs/agent-browser/tree/d0f06133e8e30f699c6ac7d435e4dd04c899beea) |
| Shared graph query guidance | [code-review-graph](code-review-graph/SKILL.md) | [tirth8205/code-review-graph](https://github.com/tirth8205/code-review-graph/tree/7ba9d17ab6fd281026b914d8da4c0dc98d013474) |

Use the project's [open-source and cost audit](../../docs/technical/TOOLING.md#supplied-repository-decisions) before installing or running new tooling. The local Entertainment wireframe serves as the design prototype.

The browser and graph skills need their respective tools to execute. The project will verify the browser runtime against an owned app flow and the graph against the first application diff. The remaining repo research is tracked in [tooling](../../docs/technical/TOOLING.md).
