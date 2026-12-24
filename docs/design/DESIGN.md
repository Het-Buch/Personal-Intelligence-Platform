# Product and interaction design

**Design draft · 14 December 2026**

[PRD](../product/PRD.md) · [Architecture](../architecture/ARCHITECTURE.md) · [Workflow diagrams](FLOWS.md)

The private workspace presents short, evidence-backed decisions alongside each module’s records. It must explain an outcome in terms the owner can act on, including a clear reason when a recommendation is held back. The first slice can be validated through a local report and normal application entry points during implementation. The descriptions below establish the eventual screen behaviour before visual design or coding.

## Visual reference

Use the [Personal Intelligence Platform Figma file](https://www.figma.com/design/VdpcccgK8ubLnm0v4RUZnU) for the web and phone-app designs. The approved mark is the pocket with a shopping tag, ticket and stock chart. Use the approved near-black `#1B1B1B` and marigold `#FFB42B` theme in both light and dark modes. See the [screen review](../planning/DESIGN_ACCEPTANCE.md#screen-review-on-24-december-2026) for the remaining sign-in screen conditions.

## Private application structure

| View | What the owner needs to see or do |
|---|---|
| Home | Latest signed-in workspace, relevant alerts, status of scheduled work, and dated decision cards. Every card opens its source evidence and associated history. Global search groups authorised results by domain and date. A revoked result disappears from counts, suggestions and history. |
| Investments | Holdings, cash, watchlists, charges, dividends and a sector breakdown with dated risk ratings and shared-exposure warnings. Show each call's style, rationale, entry range, expiry, supported quantity, holding window, warning and exit conditions. Underwater holdings show the effective sell floor, price-only break-even and the next review. Show MACD, RSI and other dated evidence in details. Show the joint plan total, remaining cash and exposure changes. Mark alternatives as replacements and indices as reference only. Provide watchlist search, removal and undo independently of holdings. |
| IPOs | Upcoming, open and listed issues with official terms, subscription evidence, risk and one-lot-per-issue recommendation. Show estimated blocked cash and confirmed debit or release separately. |
| Expenses | Import preview, reconciliation queue, monthly totals, actionable savings, recurring items, obligations, reserves and the current cash summary. Allow manual cash, payee-wide preview and undo, reserve and next-income edits, and savings feedback with realised outcomes. |
| Entertainment | Movie cards show the reason for the pick, Score not checked, a Moctale link on every card, and Keep and Discard controls. Include a verified release year. Add official version runtime and original high-resolution wallpaper when available. Add downloaded movies and shows, correct proposed matches, save finalised picks and add optional marks or post-watch ratings. The area also covers cinema comparisons and music discovery. Correct or reverse a choice without erasing independent watch history. |
| Shopping, technology and career | Ranked findings with evidence, filters, saved items, status, and actions that match domain permissions. |
| Decisions and jobs | History of recommendations, scheduled or missed tasks, retries, failures, approvals, and observed outcomes. Surface when an output is stale, awaiting evidence or awaiting approval. |
| Settings | Local-data scope, permissions, notification priorities, optional quiet hours, preference correction, exports and deletion request, model/provider settings and emergency stop. |

## Important screen states

- **Onboarding.** The first owner enrols locally. Setup shows a fresh authenticator QR, verifies its first code and shows recovery codes once. The later invitation screen distinguishes opening an invite from verifying mailbox control. Let the owner enter holdings manually or preview a supported file after sign-in.
- **Sign-in and sensitive actions.** The first web UI uses password and authenticator code. Show Use a passkey and phone linking only after the later access gate. For web step-up, reuse the code screen if fresh password proof exists and show password plus code otherwise. On the phone app, ask permission before using the device lock. Use the linked phone's verification for sensitive actions. [Authentication rules](../technical/SECURITY.md#later-web-and-phone-authentication).
- **Import preview.** Identify new, duplicate, conflicting and invalid rows. Show what would change before confirmation. On validation failure, retain the user's work and point to the problem. A repeat submission displays the existing import outcome.
- **Evidence and freshness.** Show source, timestamp, delay and affected outputs. Display old values as historical when useful. Suppress actions that depend on fresh evidence. Show a manual refresh or import option where supported.
- **Approval.** Identify the exact action, integration, target, scope, effect, and expiry. Changes to the action require a fresh decision. Distinguish an approval waiting for execution from a completed action.
- **Accessibility.** Plan keyboard order, visible focus, screen-reader labels, text for relevant images, contrast, small-screen layouts, and error messages associated with inputs. Use ordinary tables or text summaries as alternatives to charts.
- **Charts.** Start with portfolio trend, holdings concentration, allocation, expense trends, and decision outcomes. Label amounts in ₹, time range, source time and units. Provide underlying numbers. Advanced charts should answer an explicit question.
- **Offline.** Indicate the last successful job and missed runs. Catch up eligible work when the laptop returns. Permitted files can be imported locally. Jobs pause while the laptop is off.

## Follow-on module journeys

| View | Critical interaction |
|---|---|
| Cinema | Track upcoming releases. Choose a date, area and format. Compare verified showtimes and known cost components. Record title and venue feedback separately. |
| Music | Review discovery fit and listening history using favourites, replays and explicit dislikes as distinct signals. Connect an exact playlist with a revocable grant. See confirmed additions and pending reconciliation. |
| Shopping | Choose a variant and budget. Compare sellers, landed-cost completeness, dated terms and retirement of expired quotes. Show recurring complaints, suspicious review patterns and after-sales evidence. Save, dismiss, wait or choose no purchase. Ask separately about actual cost and satisfaction after use. |
| Technology | Filter findings by relevance and provenance. Save a candidate or turn it into a proposal for the development workflow. |
| Career | Check eligibility and deadline, compare a selected profile revision, review the CV draft and preparation tasks, then record or approve an exact application action. Record interest in the role separately from recruiter outcomes. Keep unknown rejection reasons unknown. |
| Approvals and privacy | Compare exact target, scope and expiry, review lost-response cases, and see the effect of revocation, automation stop, export or deletion requests. |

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
