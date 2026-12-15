# Product and interaction design

**Design draft · 14 December 2026**

[PRD](../product/PRD.md) · [Architecture](../architecture/ARCHITECTURE.md) · [Workflow diagrams](FLOWS.md)

The private workspace presents short, evidence-backed decisions alongside each module’s records. It must explain an outcome in terms the owner can act on, including a clear reason when a recommendation is held back. The first slice can be validated through a local report and normal application entry points during implementation. The descriptions below establish the eventual screen behaviour before visual design or coding.

## Private application structure

| View | What the owner needs to see or do |
|---|---|
| Home | Latest signed-in workspace, relevant alerts, status of scheduled work, and dated decision cards. Every card opens its source evidence and associated history. |
| Investments | Holdings, cash, watchlists, segments, valuation time, INR, charges, dividends, and exposure. A decision card shows what changed, the proposed action, entry range, expiry, eligible quantity, holding window, review or exit conditions, alternatives, and dated evidence. Use readable price ranges on cards and show MACD, RSI, and other supporting measurements in the evidence details. |
| IPOs | Upcoming/open/listed issues, dates, official terms, allotment assumptions, subscription evidence, amount blocked, risks and decision. |
| Expenses | Import preview, reconciliation queue, monthly totals, actionable savings, recurring items, obligations, reserves and the current cash summary. |
| Entertainment | Movie cards show the reason for the pick, Score not checked, a Moctale link on every card, and Keep and Discard controls. Include a verified release year. Add official version runtime and original high-resolution wallpaper when available. Add downloaded movies and shows, correct proposed matches, save finalised picks and add optional marks or post-watch ratings. The area also covers cinema comparisons and music discovery. |
| Shopping, technology and career | Ranked findings with evidence, filters, saved items, status, and actions that match domain permissions. |
| Decisions and jobs | History of recommendations, scheduled or missed tasks, retries, failures, approvals, and observed outcomes. Surface when an output is stale, awaiting evidence or awaiting approval. |
| Settings | Local-data scope, permissions, notification priorities, optional quiet hours, preference correction, exports and deletion request, model/provider settings and emergency stop. |

## Important screen states

- **Onboarding.** Create the owner’s session and invite-only access where enabled. Ask for the smallest amount of data needed for the chosen module. Let the owner enter holdings manually or preview a supported file.
- **Import preview.** Identify new, duplicate, conflicting and invalid rows. Show what would change before confirmation. On validation failure, retain the user's work and point to the problem. A repeat submission displays the existing import outcome.
- **Evidence and freshness.** Show source, timestamp, delay and affected outputs. Display old values as historical when useful. Suppress actions that depend on fresh evidence. Show a manual refresh or import option where supported.
- **Approval.** Identify the exact action, integration, target, scope, effect, and expiry. Changes to the action require a fresh decision. Distinguish an approval waiting for execution from a completed action.
- **Accessibility.** Plan keyboard order, visible focus, screen-reader labels, text for relevant images, contrast, small-screen layouts, and error messages associated with inputs. Use ordinary tables or text summaries as alternatives to charts.
- **Charts.** Start with portfolio trend, holdings concentration, allocation, expense trends, and decision outcomes. Label amounts in ₹, time range, source time and units. Provide underlying numbers. Advanced charts should answer an explicit question.
- **Offline.** Indicate the last successful job and any missed run. Resolve overdue local work when the laptop returns. Optional remote data remains subject to source terms and quota limits.

## Expenses

- **Month view.** Show money in, spending, money moved or invested, and what is left. Compare each category with the owner's usual month.
- **Review.** List only unclear rows and say what is unclear. The rest of the import stays usable.
- **Savings.** Show each suggestion in rupees a month with the payments behind it. Offer **Good idea** and **Worth it to me**. The second stops that suggestion and needs no explanation.
- **Safe to invest.** Show the figure, its date, its expiry and each amount subtracted. When it is missing or out of date, say what to import.

## Entertainment collection

- **Add collection.** Choose a local folder once or paste one title per line. Show the connected folder, last successful scan, and new items awaiting review. Provide Scan now and Disconnect controls. A disconnected or unavailable folder leaves saved titles and reviews accessible.
- **Review matches.** Show the original name beside the recognised title, release year and movie or show type. Give the owner controls to correct, skip or confirm rows. Make unresolved matches visible and allow the owner to save the resolved rows first.
- **Collection and saved picks.** Offer optional **Loved**, **Liked**, **Didn't like** and **Not watched** marks. Leave unmarked imports at **Watch status unknown**. Explain that choosing a reaction also records the title as watched.
- **Shortlist.** Show several taste matches when available. Tell the owner that **Keep** confirms they checked that Perfection + Go For It exceeds 80%. **Discard** offers optional Low score, Already watched, Not my type and Not now reasons. Keep and Discard affect only the chosen title.
- **After watching.** Save a score out of 10 and optionally a few words from the title details. Show when feedback is saved. Allow editing or removing it. Use the latest saved feedback the next time recommendations are generated. Keep the optional verdict on how well a recommendation fit separate from the title score.
- **Design preview.** Follow the [Entertainment wireframe](ENTERTAINMENT_WIREFRAME.md) to walk through sample collection, correction and rating screens.

## Public portfolio phase

The public site may show approved projects, skills, résumé material, and a contact route. Any private career context used to draft an update stays in the private app. The owner reviews the exact public content before publication. The public site has a separate data boundary and launch checklist. See WEB-01 and the [PRD launch requirements](../product/PRD.md).
