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
| CORE-04 | Controlled actions | Tool permissions and approval rules apply to the exact action and target. Trades and IPO applications are executed by the owner. Email sending, purchases, submitting job applications, and deleting source files require explicit approval. The owner can stop new agent actions. |
| CORE-05 | Monitoring and delivery | Jobs expose time, state, and latest successful run. Alerts support priorities, quiet hours, and duplicate suppression. Default notifications omit private financial values. A missed run is visible and can be safely re-run. |
| CORE-06 | Context and preferences | The owner can inspect and correct preferences and view recommendation history. Each domain learns from its own feedback and reads shared facts through declared interfaces. |
| NFR-01 | Zero recurring service charges | The first milestone runs using existing hardware and local or free tools. Paid dependencies, billing details, and overages require owner approval. |
| NFR-02 | Privacy and recovery | Keep secrets server-side, restrict source folder access, minimise external sharing, redact logs, and demonstrate backup restoration and owner data export or deletion. |
| NFR-03 | Reliability and usability | Track freshness, retry safely, and explain degraded states. The eventual web interface supports keyboard access, readable contrast, smaller screens, clear input errors, and charts that explain the owner’s decisions. |
| NFR-04 | Independent verification | A reviewer independent of the implementation challenges assumptions. Executed tests and inspected outcomes are required to accept a feature or release. |

## Domain requirements

| ID | Module | Required behaviour and acceptance |
|---|---|---|
| INV-01 | Investments and portfolio | Import holdings, trades, cash, and dividends. Track Indian and US equities, eligible fractional US shares, INR and USD, and searchable supported securities and indices. Preserve share precision and account for dividends, splits, buybacks, demergers, and cost basis. Support the workflow through manual entry or permitted file import without an Angel One account or brokerage credentials. |
| INV-02 | Investment decisions | Evaluate short-, medium-, and long-term horizons, dividend objectives, valuation, fundamentals, trends, evidence, risks, concentration, and alternatives. Show action, entry price range and expiry, eligible quantity, estimated holding window, review or exit conditions, expected net return, and downside where supported. Include MACD and RSI among the engineered features behind the decision. Count short-term windows in exchange trading sessions from a confirmed fill. Expiry prompts a review and only a defined exit rule can generate a sell recommendation. Include charges, FX and applicable tax treatment where verified. Recommend waiting when inputs or opportunity quality are insufficient. |
| INV-03 | Performance | Retain time-stamped recommendations and outcomes. Evaluate net returns, benchmarks, drawdown, risk, fees, and relevant opportunity costs. Use point-in-time inputs for backtests. Keep the owner’s approval or preference separate from measured results. |
| IPO-01 | Indian IPOs | Track mainboard and SME issues from discovery to listing. Evaluate official issue terms, subscription, lot sizes, valuation, liquidity, allotment uncertainty, listing scenarios, and blocked cash. Apply stricter risk criteria to SMEs. Treat GMP as unofficial context. |
| EXP-01 | Expenses and savings | Preview monthly statement imports. Reconcile overlapping statements, transfers, refunds, recurring expenses, and confirmed categories. Track obligations and reserves and publish a dated safely investable cash estimate. Identify savings while preserving spending the owner values. |
| MOV-01 | Movies and series | Discover titles that fit taste and known watch history. Every movie card includes title, verified release year and official runtime for the recommended version, direct Moctale title link and verified Meter values, and a genuine high-resolution wallpaper with its source link. Source film metadata and artwork independently of TMDB. **Perfection + Go For It must exceed 80%**. A score of 80% or an unverified score cannot qualify. Save the owner's finalised picks. Import local movie and show names from a chosen folder or pasted list, discover newly downloaded names automatically, and preview and correct matches before saving. Offer optional Loved, Liked, Didn't like and Not watched marks, plus a post-watch score out of 10 and optional comments. Apply saved feedback to the next recommendations. Learn from passes without requiring explanations. Avoid duplicates and add to external destinations only within the owner's authorisation. |
| CIN-01 | Cinema | Compare suitable titles, venues, screen and sound format, showtimes, and total cost where available. Incorporate booking fees and travel or parking when known. Learn title and venue preference independently. |
| MUS-01 | Music | Use permitted libraries and playback signals, distinguish skips from dislikes, and track discovery feedback. Deduplicate recordings and add only to explicitly authorised playlists. |
| SHP-01 | Shopping | Prioritise Reddit for ownership experiences. Verify specifications, warranty and seller terms against authoritative sources. Compare reliability, recurring complaints, total price, alternatives, and the option to wait. |
| TEC-01 | Technology | Track relevant software, AI, developer tools, hardware, and security updates. Rank findings by relevance, freshness, evidence, and practical value. Platform changes go through the development workflow. |
| CAR-01 | Career | Use an owner-approved CV, projects, skills, and preferences to find suitable openings and identify skill gaps and preparation needs. Track application status and learn the reason behind rejections. External submissions require approval. |
| WEB-01 | Public portfolio, later | Show approved professional information, projects, skills, and contact options. Publish only owner-approved material. Apply public-page SEO, accessible content, and clear form feedback. The public site receives no private app data or credentials by default. |

Mutual funds remain a future investment addition. Research and publications are outside the agreed product scope. ETF opportunity coverage needs a decision because the portfolio may include existing funds even if the opportunity scanner is initially equity-only.

## First milestone

The owner imports a portfolio/watchlist and approved end-of-day prices, runs a daily summary, and reviews exposure, source freshness, and withheld decisions. Use a permitted free source where verified and a manual file while provider access is pending. The report stays useful during the model-free path. A retried run only produces one report. A stale or missing price includes a clear reason and cannot produce an actionable price-dependent decision. Use synthetic or authorised local inputs for verification.

The broader product is designed now. Initial implementation sequencing, including expenses and entertainment, is in the [implementation plan](../planning/IMPLEMENTATION_PLAN.md).

## Launch requirements

Private and public surfaces both need accessible interactions, honest claims, data minimisation, SDK review, licensed assets, and clear privacy and deletion controls. Review privacy, terms, cookie disclosures, consent, refund terms, business details, age-related consent, and email unsubscribe behaviour against the actual audience, features, data use, and charges before public launch. For the public portfolio, also cover a custom 404, page metadata, Open Graph, favicon, sitemap and robots rules, responsive images, clear calls to action where appropriate, and contact form loading, error, and confirmation states. Analytics or tracking requires an explicit purpose and implementation decision.
