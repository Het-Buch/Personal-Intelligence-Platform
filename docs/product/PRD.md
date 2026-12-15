# Product requirements

**Personal Intelligence Platform · Design baseline · 14 December 2026**

The product is a private personal agent that evaluates opportunities across finance, entertainment, shopping, technology, and career. It uses source evidence and personal preferences to produce decisions the owner can understand, review, and act on. The first proposed milestone is Indian equity monitoring at **₹0/month in recurring service charges**. The production design covers every agreed module.

Project history is in the [discussion transcript](../transcripts/Full%20Discussion%20Transcript.html). The [decision register](../architecture/DECISIONS.md) distinguishes owner requirements from candidate tools and open decisions.

## Shared requirements

| ID | Requirement | Acceptance |
|---|---|---|
| CORE-01 | Private access, ownership checks, and domain permissions | A signed-in account can read and change only authorised records, including when it supplies a different resource ID. Workers apply the same scope. |
| CORE-02 | Safe import and evidence | Imports can be previewed, corrected, and repeated. Each committed result retains source, source time, ingestion time, and freshness. An ambiguous item enters review with its reason. |
| CORE-03 | Decision records and outcomes | Record recommendation, evidence, alternatives, uncertainty, rule version, action status, and observed outcome where available. Corrections create new records with a link to the former result. |
| CORE-04 | Controlled actions | Tool permissions and approval rules apply to the exact action and target. Trades and IPO applications are executed by the owner. Email to anyone other than the owner, purchases, submitting job applications, and deleting source files require explicit approval. The owner can stop new agent actions. |
| CORE-05 | Monitoring and delivery | Jobs expose time, state, and latest successful run. Email alerts go only to the owner's own address, at any time of day, as one daily summary plus urgent alerts, with no approval needed for each one. Alerts support priorities and duplicate suppression. Quiet hours are optional and off by default. Notifications may name a stock, the suggested action and its market price range. They leave out quantities, balances, holdings value and profit or loss. A missed run is visible and can be safely re-run. |
| CORE-06 | Context and preferences | The owner can inspect and correct explicitly supplied preferences and view recommendation history. Entertainment learning inferred from decisions stays internal. Each domain learns from its own feedback and reads shared facts through declared interfaces. |
| NFR-01 | Open-source stack at zero recurring cost | The system runs on existing hardware using approved open editions and local tools. Verify the exact licenses and the absence of paid runtime, build and release dependencies. The allowed free exceptions are listed in [D-042](../architecture/DECISIONS.md). |
| NFR-02 | Privacy and recovery | Keep secrets server-side, restrict source folder access, minimise external sharing, redact logs, and demonstrate backup restoration and owner data export or deletion. |
| NFR-03 | Reliability and usability | Track freshness, retry safely, and explain degraded states. The eventual web interface supports keyboard access, readable contrast, smaller screens, clear input errors, and charts that explain the owner’s decisions. |
| NFR-04 | Independent verification | A reviewer independent of the implementation challenges assumptions. Executed tests and inspected outcomes are required to accept a feature or release. |

## Domain requirements

| ID | Module | Required behaviour and acceptance |
|---|---|---|
| INV-01 | Investments and portfolio | Import holdings, trades, cash, and dividends. Track Indian equities listed on NSE and BSE in INR with whole shares, and support search across eligible securities and indices. Preserve recorded quantities and account for dividends, splits, buybacks, demergers, and cost basis. Support the workflow through manual entry or permitted file import without an Angel One account or brokerage credentials. |
| INV-02 | Investment decisions | Evaluate short-, medium-, and long-term horizons, dividend objectives, valuation, fundamentals, trends, evidence, risks, concentration, and alternatives. Show action, entry price range and expiry, eligible quantity, estimated holding window, review or exit conditions, expected net return, and downside where supported. Include MACD and RSI among the engineered features behind the decision. Count short-term windows in exchange trading sessions from a confirmed fill. Expiry prompts a review and only a defined exit rule can generate a sell recommendation. Include charges and applicable tax treatment where verified. Enforce the ₹3,000 per-stock buy cap. Recommend waiting when inputs or opportunity quality are insufficient. |
| INV-03 | Performance | Retain time-stamped recommendations and outcomes. Evaluate net returns, benchmarks, drawdown, risk, fees, and relevant opportunity costs. Use point-in-time inputs for backtests. Keep the owner’s approval or preference separate from measured results. |
| IPO-01 | Indian IPOs | Track mainboard and SME issues from discovery to listing. Evaluate official issue terms, subscription, lot sizes, valuation, liquidity, allotment uncertainty, listing scenarios, and blocked cash. Apply stricter risk criteria to SMEs. Treat GMP as unofficial context. The ₹3,000 stock buy cap does not apply to applications. Size an application by the issue lot and safe-to-invest cash. After listing, the cap applies to any further buys. |
| EXP-01 | Expenses and savings | Preview monthly statement imports. Reconcile overlapping statements, transfers, refunds, recurring expenses, and confirmed categories. Track obligations and reserves and publish a dated safely investable cash estimate. Identify savings while preserving spending the owner values. |
| MOV-01 | Movies and series | Discover titles that fit taste and known watch history. Show taste-matched films with the label **Score not checked** and a Moctale link on every card. The link opens the matched title page, or a **Find on Moctale** search when no page is matched yet. **Keep** attests that the owner checked **Perfection + Go For It > 80%** and saves that film. Show a verified release year. Add official version runtime and genuine high-resolution wallpaper with sources when available. Missing runtime or wallpaper leaves the film visible. Source metadata and artwork independently of TMDB. **Discard** applies to one title and accepts an optional reason. Import local movie and show names from a chosen folder or pasted list, discover newly downloaded names automatically, and preview and correct matches before saving. Offer optional Loved, Liked, Didn't like and Not watched marks, plus a post-watch score out of 10 and optional comments. Apply saved feedback to the next recommendations. Learn from explicit discards without requiring explanations. Avoid duplicates and add to external destinations only within the owner's authorisation. |
| CIN-01 | Cinema | Compare suitable titles, venues, screen and sound format, showtimes, and total cost where available. Incorporate booking fees and travel or parking when known. Learn title and venue preference independently. |
| MUS-01 | Music | Use permitted libraries and playback signals, distinguish skips from dislikes, and track discovery feedback. Deduplicate recordings and add only to explicitly authorised playlists. |
| SHP-01 | Shopping | Prioritise Reddit for ownership experiences. Verify specifications, warranty and seller terms against authoritative sources. Compare reliability, recurring complaints, total price, alternatives, and the option to wait. |
| TEC-01 | Technology | Track relevant software, AI, developer tools, hardware, and security updates. Rank findings by relevance, freshness, evidence, and practical value. Platform changes go through the development workflow. |
| CAR-01 | Career | Use an owner-approved CV, projects, skills, and preferences to find suitable openings and identify skill gaps and preparation needs. Track application status and learn the reason behind rejections. External submissions require approval. |
| WEB-01 | Public portfolio, later | Show approved professional information, projects, skills, and contact options. Publish only owner-approved material. Apply public-page SEO, accessible content, and clear form feedback. The public site receives no private app data or credentials by default. |

Mutual funds remain a future investment addition. US equities, fractional shares and foreign currency are outside the agreed scope. Research and publications are outside the agreed product scope. ETF opportunity coverage needs a decision because the portfolio may include existing funds even if the opportunity scanner is initially equity-only.

## Proposed stock agent rules

The following rules are proposed for the actionable equity phase. The existing monitoring milestone uses dated data, exposure and descriptive reports. See [technical contracts](../technical/TECHNICAL_REQUIREMENTS.md#proposed-equity-decision-contract) for acceptance boundaries. The ₹3,000 limit in rule 5 is accepted in [D-035](../architecture/DECISIONS.md).

1. Seek the best evidence-supported net return within approved risk limits, after applicable costs and taxes. Require a credible expected advantage over the market benchmark for new buys or adds. Use the Nifty 50 on a comparable total-return basis. When the advantage is unclear, return Wait for new capital.
2. Return Buy, Add, Hold, Reduce, Sell or Wait per evaluated title with the reason. For a proposed trade, give the relevant price range, quantity, estimated holding window where applicable, and exit or invalidation conditions.
3. Reassess each holding at the current price and ask whether it would qualify as a new buy today. Use that result as an input. Recommend Reduce or Sell when an exit rule supports it, including broken thesis, a breached limit, or a better alternative after switching costs and tax. Ignore break-even as a strategy trigger and retain cost basis for tax calculations.
4. Add to a falling position only when the latest results support the thesis, the price sits within a fresh entry range and the proposed trade fits the limit in rule 5.
5. Never put more than **₹3,000** into one stock. The buy quantity is ₹3,000 less the money already in that stock, divided by the price and rounded down to whole shares. At ₹2,500 a share, buy 1. At ₹100, buy 30. Above ₹3,000 a share, buy none and return Wait with that reason. For a price range, use the highest price in it. Charges are extra. Free cash after reserves and commitments can lower the quantity and never raise it. A holding already above ₹3,000 gets no further buys and is not sold for that reason alone. Cap sell quantity by eligible shares held. IPO applications are outside this limit, as recorded in [D-040](../architecture/DECISIONS.md).
6. Attach the source and as-of time to each input and link derived values to their inputs and rule version. Use fresh verified data for decisions. News, Reddit and tips can trigger research. Verified facts determine the outcome.
7. State a weak idea plainly. Change the decision when new evidence, a verified correction, or a documented owner constraint changes the case. Record why.
8. Follow up every logged call after 30, 90 and 180 days. Compare with the same index using action-appropriate evaluation, and report underperformance, missed opportunities and incomplete evidence.
9. Limit this stock workflow to shares bought with available cash. The owner executes every trade. Derivatives, shorting and borrowed purchases are outside this workflow.

## Proposed expense rules

The following rules are proposed for the expense phase. See the [technical contract](../technical/TECHNICAL_REQUIREMENTS.md#proposed-expense-contract) for matching rules and the formula.

1. Import monthly bank, card and UPI statements as PDF, CSV or Excel, and accept cash spending by hand. Process files on the laptop. Never ask for a bank password, PIN or OTP. Use a statement-file password once to open the file and never store it.
2. Count each transaction once, including when statements overlap. Keep two genuine payments of the same amount on the same day. Send unclear pairs to review.
3. Check the arithmetic. Opening balance plus money in, less money out, must equal the closing balance on bank and card statements. Mark a statement that fails as incomplete and keep it out of the safe to invest figure. UPI exports add payee detail to bank payments and are not a separate account.
4. Leave own-account transfers, investments and card bill payments out of spending. Subtract a refund from the purchase it reverses.
5. Sort spending into categories. An owner correction applies to that payee's past and later entries and can be undone.
6. Find recurring payments. Show new ones, price rises and upcoming renewals.
7. Suggest savings in rupees a month, largest first. Offer cheaper ways to keep what the owner values and never suggest giving it up. Drop a rejected suggestion unless its cost later rises by a fifth or more.
8. Publish one figure, **safe to invest**: the balance, less everything expected to go out before the next income, less the money kept aside. It is never below ₹0. The proposed money kept aside is 3 months of usual essential spending.
9. Date the figure. It expires 35 days after the last statement date. After that the stock rules return Wait for new buys and say the figure is out of date.
10. Keep raw statements in `private-data/` and show only the last four digits of an account number. Send no statement content to an AI provider, an email or another module. Stocks receives the figure, its date, its expiry and its status.

## Proposed stock agent rules

The following rules are proposed for the actionable equity phase. The existing monitoring milestone uses dated data, exposure and descriptive reports. The India-only scope and the ₹3,000 buy cap have been accepted in [D-034 and D-035](../architecture/DECISIONS.md). See [technical contracts](../technical/TECHNICAL_REQUIREMENTS.md#proposed-equity-decision-contract) for acceptance boundaries.

1. Seek the best evidence-supported net return within approved risk limits, after applicable costs and taxes. Require a credible expected advantage over the market benchmark for new buys or adds. Use the Nifty 50 total-return benchmark for Indian equities on a comparable basis. When the advantage is unclear, return Wait for new capital.
2. Return Buy, Add, Hold, Reduce, Sell or Wait per evaluated title with the reason. For a proposed trade, give the relevant price range, quantity, estimated holding window where applicable, and exit or invalidation conditions.
3. Reassess each holding at the current price and ask whether it would qualify as a new buy today. Use that result as an input. Recommend Reduce or Sell when an exit rule supports it, including broken thesis, a breached limit, or a better alternative after switching costs and tax. Ignore break-even as a strategy trigger and retain cost basis for tax calculations.
4. Add to a falling position only when the latest results support the thesis, the price sits within a fresh entry range and the proposed trade fits the per-stock limit.
5. Cap stock purchases at **₹3,000 per stock** before charges. Subtract the purchase cost of shares still held and pending buy amounts. Use the highest entry price and round down to whole shares. Reserve charges from free cash. Free cash and other approved risk limits can lower the quantity. When no whole share fits, return Wait with the reason. An existing position at or above the cap gets no further buys. Cap sell quantity by eligible shares held. IPO applications follow [D-040](../architecture/DECISIONS.md).
6. Attach the source and as-of time to each input and link derived values to their inputs and rule version. Use fresh verified data for decisions. News, Reddit and tips can trigger research. Verified facts determine the outcome.
7. State a weak idea plainly. Change the decision when new evidence, a verified correction, or a documented owner constraint changes the case. Record why.
8. Follow up every logged call after 30, 90 and 180 days. Compare with the same index using action-appropriate evaluation, and report underperformance, missed opportunities and incomplete evidence.
9. Limit this stock workflow to shares bought with available cash. The owner executes every trade. Derivatives, shorting and borrowed purchases are outside this workflow.

## First milestone

The owner imports a portfolio/watchlist and approved end-of-day prices, runs a daily summary, and reviews exposure, source freshness, and withheld decisions. Use a permitted free source where verified and a manual file while provider access is pending. The report stays useful during the model-free path. A retried run only produces one report. A stale or missing price includes a clear reason and cannot produce an actionable price-dependent decision. Use synthetic or authorised local inputs for verification.

The broader product is designed now. Initial implementation sequencing, including expenses and entertainment, is in the [implementation plan](../planning/IMPLEMENTATION_PLAN.md).

## Launch requirements

The full production scope applies to the private app and later public portfolio. Use the applicable checks below for each surface. Record a reason for an inapplicable item and evidence for each applicable one. Verify the actual feature, data use and audience before release. Use the [testing plan](../planning/TESTING.md) and [release record](../planning/VERSIONING.md#release-record).

| Area | Production requirements and launch evidence |
|---|---|
| Privacy and user control | Publish accurate privacy and terms pages where applicable. Use an applicable cookie policy and consent banner for optional cookies. Verify form consents, collect only necessary data, audit each third-party SDK, and exercise the data deletion request. |
| Honest presentation and commerce | Verify there are no dark patterns, hidden fees, fake reviews or unsupported claims. Provide accurate business details where relevant and disclose fees before confirmation. Add refund terms when taking payments. Apply age and consent controls when collecting children's data. |
| Email and contact | Publish a real owner-approved contact address or channel appropriate to the surface. Include unsubscribe for applicable emails and verify it works. |
| Accessibility and mobile | Check meaningful image alt text, contrast and keyboard navigation. Test mobile breakpoints and responsive layouts. Confirm the primary public action is visible above the fold. Check a sticky mobile action where appropriate for the page. |
| Errors, forms and completion | Exercise a custom 404, loading states, form validation and recovery, and the success or thank-you screen after submission. |
| Public discovery and media | Verify per-page meta titles and descriptions, favicon set, robots.txt, sitemap.xml, Open Graph imagery, and appropriate indexing of public routes. Compress images and record font and image rights. Keep private routes and data outside public discovery. |
| Analytics | Define the purpose and consent requirements before enabling analytics. If approved, use an eligible self-hosted or first-party implementation and verify events, retention and opt-out. |
| Security and runtime | Verify ownership and row-level policies, two-step login, secret handling, least-privilege tools, action approval, audit evidence and the kill switch. Exercise restart recovery, idempotency, backup restore and access isolation. |
| Release and scale | Use reviewed build scripts, local secret checks, an agreed cooldown and explicit release approval. Verify load, job latency, availability and recovery against documented targets before adding scaling infrastructure. Use independent review and executed release evidence. |

For the public portfolio, select hosting separately. A zero-recurring-cost publishing route that satisfies the open-source rule is still open.
