# Your platform in one page

**Draft 3 · 16 December 2026 · Design only**

Your first useful result would be a daily report on your Indian shares and watchlist. It would show what changed, which prices are missing and how your holdings are spread. You place every trade and IPO application yourself. The recurring service budget is **₹0**.

## What runs and what stays private

The private app, background jobs and database run on your Windows laptop. While it is asleep or off, checks stop. On waking, the app catches up and labels stale information. Until a price source is cleared for this use, testing uses made-up examples. A daily file you download yourself is the proposed route, subject to the data terms.

The app stores your holdings, statement imports, confirmed expenses, watchlists, ratings, job information and decision history locally. It reads media filenames only from folders you choose. Private files stay out of Git and hosted testing. You sign in with two steps. Other accounts cannot access your records. Internal movie taste estimates stay hidden. You can correct your own choices and ratings.

Email alerts go only to your verified address and omit private figures. Reading your inbox is off. Uncertain actions stop for review. You can stop new actions. Before using real records, check disk protection, store recovery keys separately and prove that a backup can be restored safely.

## Proposed order

| Phase | What you get |
|---|---|
| 0 | Agree on the design and remaining choices. |
| 1 | Local sign-in, safe imports, recovery and scheduled work tested with invented records. |
| 2 | Daily Indian stock report with dated prices and reasons for missing information. |
| 3 | Expenses, savings, upcoming bills and money available after reserves. |
| 4 | Tested stock and IPO assessments within cash and risk limits. The ₹3,000 cap covers stock principal and pending buys. IPOs use a separate lot rule. |
| 5 | Movie and show recommendations, cinema comparisons, music discovery and personal preferences. |
| 6 | Shopping comparisons, technology updates and job matching. |
| 7 | Complete private screens, accessibility and recovery checks on supported devices. |
| 8 | A separate public portfolio showing only the content you approve. |

## Feedback for testing

Plan for about **500 labels** across three modules. That means 100 music picks, 100 job results and 300 expense categories before counting usable feedback from normal use. Confirming imported categories, rating a pick or explicitly saving or dismissing a job can supply a label when the reason is clear. The remaining work is the number of eligible labels still missing in each module. [Evaluation protocol](EVALUATION.md#module-acceptance)

## Decisions still yours

- Confirm the order, the [nine stock rules](../product/PRD.md#proposed-stock-agent-rules) and [ten expense rules](../product/PRD.md#proposed-expense-rules). Set loss and concentration limits, reserves, cash expiry and the IPO ceiling. One lot is a suggestion.
- Confirm the price-file routine, which music app you use, Wikidata for movie discovery, and whether the first screen should be expenses in Phase 3 or entertainment in Phase 5.
- Choose backup storage and key custody. Decide separately on a private repository, inbox access, GitHub Pages hosting and installing WSL in Phase 4. Existing restrictions remain in effect until changed.

The design passed independent review and awaits your approval. On 17 December 2026, the reviewer verified after restart that PostgreSQL listens only on `127.0.0.1` and that its access rules allow only local and loopback connections. Finding 16 is closed. Phase 1 uses synthetic records while later product choices are still open. [Open decisions and checks](DESIGN_ACCEPTANCE.md#decisions-and-validation-gates)
