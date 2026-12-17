# Critical workflows

[Design](DESIGN.md) · [Architecture](../architecture/ARCHITECTURE.md) · [Technical contracts](../technical/TECHNICAL_REQUIREMENTS.md)

## Portfolio or statement import

```mermaid
flowchart TD
    Start[Select local file or enter records]
    Check[Check permission and parse]
    Preview[Preview valid rows, conflicts and duplicates]
    Review{Confirm resolved import?}
    Commit[Commit accepted rows and job together]
    Refresh[Run refresh and show latest state]
    Reject[Retain preview for correction]
    Start --> Check --> Preview --> Review
    Review -->|Yes| Commit --> Refresh
    Review -->|No| Reject --> Preview
```

The preview belongs to its owner and records the parser version and input fingerprint. Import confirmation references that preview and its version. A repeat confirmation resolves to the original result. Two overlapping statement uploads are reconciled by account and transaction identity before they affect totals. Ambiguous matches remain visible for manual resolution. A correction updates the relevant read model or generates a new cash summary while keeping the prior evidence trace.

## Scheduled investment monitoring

```mermaid
flowchart TD
    Run[Claim scheduled run]
    Data[Load permitted end-of-day prices, confirmed fills and portfolio version]
    Fresh{Valid and fresh for this action?}
    Degraded[Record degraded state and show available history]
    Calc[Compute features and evaluate exposure, scenarios and open positions]
    Rules[Apply evidence, capital and permission rules]
    Record[Commit decision, report and delivery intent]
    Deliver[Send authorised notification once or reconcile]
    Run --> Data --> Fresh
    Fresh -->|Yes| Calc --> Rules --> Record --> Deliver
    Fresh -->|No| Degraded --> Record
```

When the laptop sleeps or shuts down, the runner stops. On startup, it finds missed or expired jobs and applies the configured catch-up policy. A duplicate job can reuse or resume a recorded run. If a delivery succeeds but the app misses the response, the adapter reconciles through a provider receipt or idempotency key where available. If neither is available, put the action into review before re-sending. Notifications and manual report refreshes never submit orders.

### Equity entry, holding and exit

1. A watchlist setup shows an entry price range, the conditions that must still hold, and when the setup expires. The setup is eligible from the first full trading session after publication. If it expires before an entry or no setup qualifies, return **Wait** with the reason.
2. A price touching the range during an eligible session is a signal to review. The owner records the actual fill through manual entry or import. Count the session after the recorded fill as holding day 1 using the exchange calendar. The fill date and price drive position-specific calculations. For a buy or add, apply the ₹3,000 per-stock cap to the cost already invested and pending buys. Show whole shares sized at the top of the entry range. Use available cash and estimated charges when checking affordability.
3. Review open positions after each valid market close. A target range, adverse price level, or changed thesis can prompt an earlier exit recommendation. At the end of the estimated window, reassess and show **Hold**, **Reduce**, or **Sell** with the reason. A predefined time-based exit can trigger an exit recommendation. The owner decides and executes every trade. For longer-term positions, show a dated review and thesis conditions.
4. Open one portfolio-wide plan. Review the joint cost and exposure before opening any replacement. Recalculate on substitution, expiry or a verified change. After recording an external order, reconcile its partial fills or cancellation. Show unresolved overlaps in review and withhold affected quantities.
4. Display the data session and freshness with each decision. Use daily high and low for price-based exit checks starting with the first full trading session after the fill. The fill-session bar cannot establish a post-fill threshold hit. A completed eligible daily bar can show that a level was reached. When both thresholds were inside one bar, flag the event order as unknown. Gaps and ambiguous bars cannot establish an execution price, sequence, or fill.

## Expenses to investable cash

```mermaid
flowchart TD
    Import[Import the month's statements]
    Balance{Opening and closing balance agree?}
    Fix[Show the rows to fix]
    Sort[Remove duplicates and sort spending]
    Savings[Show recurring payments and savings]
    Cash[Work out safe to invest]
    Stocks[Stock rules subtract later buys and IPO blocks]
    Import --> Balance
    Balance -->|No| Fix --> Balance
    Balance -->|Yes| Sort
    Sort --> Savings
    Sort --> Cash --> Stocks
```

The [expense rules](../product/PRD.md#proposed-expense-rules) and [contract](../technical/TECHNICAL_REQUIREMENTS.md#proposed-expense-contract) define each step.

1. Expense analysis publishes a versioned safe to invest figure with its as-of date, expiry, status, and the obligations and reserve already subtracted.
2. Finance Commitments checks expiry and scope, then subtracts active IPO blocks, remaining pending buys and verified debits absent from the summary. Match each debit by its economic effect and statement inclusion. Transition part of a pending buy to the verified debit on a partial fill. Count each portion once across reservation, settlement and statement refresh. See the [financial write boundaries](../technical/DATABASE_DESIGN.md#financial-write-boundaries).
3. A corrected statement, closed reservation or newly blocked amount invalidates dependent allocations. Recompute against the latest state before recommending a quantity.
4. Investments receives the authorised summary fields. Raw bank data and statement storage stay with Expenses.

## Local movie and show collection

1. From Entertainment, choose an authorised folder on the laptop or paste a title list. A folder choice can persist for automatic name discovery. A pasted list can carry optional year, type and existing feedback using the [import format](../technical/TECHNICAL_REQUIREMENTS.md#local-media-collection).
2. Preview the original name and proposed title, year and type. The owner can correct, confirm or skip each match. Stage unresolved titles for review, and save the confirmed entries in one repeatable import. A new series episode can attach to the same series entry.
3. Discover newly added names on scheduled scans and on startup after a missed run. Put new names in the review queue and reuse accepted matches for unchanged entries. Restart, repeat scans and overlapping pasted lists leave confirmed titles and feedback intact. A missing folder or file updates availability only. Disconnect stops discovery and leaves saved records accessible.
4. On a collection or saved pick detail, the owner may leave the title unmarked or choose **Loved**, **Liked**, **Didn't like** or **Not watched**. The first three confirm watched status. A post-watch score or note can be added after confirming viewing. A saved score is available to the next recommendation run. Neither importing a work nor detecting it on disk confirms that it was watched.

## Movie recommendation and bucket list

```mermaid
flowchart TD
    Discover[Discover titles and attach a Moctale link]
    Taste[Rank for taste and viewing history]
    Show[Show shortlist with Score not checked]
    Open[Open Moctale to check the combined score]
    Keep[Keep and confirm above 80 percent]
    Save[Save to private watchlist]
    Discard[Discard with an optional reason]
    Review[Accept voluntary post-watch feedback]
    Learn[Update internal ranking]
    Discover --> Taste --> Show
    Show --> Open --> Keep --> Save --> Review --> Learn
    Show --> Discard --> Learn
    Save --> Learn
```

Exclude titles marked watched unless the owner requests rewatch suggestions. Every card carries a Moctale link. Use the matched title page once it is confirmed and a **Find on Moctale** search until then. Missing official runtime or authentic wallpaper leaves a card visible. The [movie evidence rules](../technical/TECHNICAL_REQUIREMENTS.md#movie-recommendation-evidence) define discovery and optional metadata.

**Keep** confirms the owner checked that **Perfection + Go For It exceeds 80%**. If the score is 80% or lower, absent or contradictory, the owner leaves the title unchecked or discards it. Keep records the owner confirmation and saves the title once, including when retried. It does not read Moctale scores or mark the film watched. External saves remain subject to destination authorisation.

**Discard** records an outcome for that title only, with an optional reason. Leaving other films untouched produces no feedback. The owner can give feedback after watching. The [memory rules](../technical/MEMORY.md#movie-preferences) govern which signals change ranking. The internal learning reference has no user-facing page or endpoint.

## Cinema

1. Choose area, date, language, party size and format. With a live grant, match a movie shortlist ID to an upcoming release. Without it, use an independently selected title.
2. Open a [booking link](../technical/PROVIDERS.md#movies-and-cinema) in the owner's browser. Record venue, screen, start time and zone, source and observation time. Compare matching dates, versions and party sizes.
3. Add ticket subtotal, mandatory fees, taxes, transport and parking once. Label missing components and show a known subtotal. Ask Expenses only for an authorised affordability result.
4. If a show is cancelled, already started or the price cannot be confirmed, flag it and require a fresh quote. Leave booking to the owner. A venue dismissal changes venue preference only. Save movie feedback separately.

## Music

1. Choose a permitted library or enter titles manually. Resolve artist, recording, version and duration. Keep live, studio and remastered versions distinct. Ask for a correction if a match is ambiguous.
2. Rank eligible recordings using explicit favourites, listening history and permitted soundtrack leads. A skip alone does not establish dislike. Store reactions by recording and source revision.
3. Show the exact playlist and proposed additions. Check [provider eligibility](../technical/PROVIDERS.md#music), owner grant, target, revision and deduplication before any write. Default to a local shortlist.
4. On revocation, stop. On lost acknowledgement, mark Unknown and compare the provider's current membership or receipt before any retry. If access is unavailable, preserve local choices without declaring a successful addition.

## Shopping

1. Enter requirements, region, budget and product links. Use [owner-opened references](../technical/PROVIDERS.md#shopping-and-technology). Confirm exact variant, quantity, condition, seller and warranty region before comparing.
2. Record dated item price, delivery, taxes, eligibility-limited discounts, return conditions, service support and replacement costs. Separate manufacturer evidence from owner reports and flag repeated or suspicious review patterns.
3. Compare like-for-like totals and request a budget result only with permission. A missing fee, expired offer or conditional promotion prevents a definitive cheapest or affordable claim. Show the missing evidence, Wait and Skip options.
4. Save, dismiss or follow the link. Never place an order automatically. Collect actual purchase price, dated comparison baseline and satisfaction separately. If a quote changes, invalidate old savings claims.

## Technology

1. Select topics, components and installed versions explicitly. Fetch only [eligible public metadata](../technical/PROVIDERS.md#shopping-and-technology) without sending a private dependency inventory.
2. Deduplicate by upstream project, advisory or release ID and revision. Compare affected versions locally. Trace a community report to an upstream advisory or release. Keep unresolved conflicts visible.
3. Rank relevance, urgency and compatibility. Show the applicable version, evidence, date, licence and suggested follow-up. A withdrawn advisory supersedes its earlier alert. An unavailable source retains dated history only.
4. Dismiss, save or create a development proposal. Dependency changes follow reviewed builds, cooldown and rollback checks. No update can silently run from a finding.

## Career

1. Select a local CV revision, target roles, location constraints and approved employers. Use [eligible public boards](../technical/PROVIDERS.md#career-communications-and-public-site) or a manually entered posting. Never send a CV to discovery services.
2. Match the employer and opening ID. Check deadline, region, requirements and source. Merge duplicates while preserving their origins. Prompt for missing facts instead of inventing experience.
3. Show fit evidence, skill gaps and preparation. Save or dismiss the role independently of applying. Use only explicitly shared skill IDs or a hypothetical expense comparison across domains.
4. Recheck the live opening, destination and exact CV before any supported submission. A change invalidates approval. Default to owner submission. After an uncertain response reconcile before retry. Track application status and confirmed employer reasons separately from the owner's preferences.

## Public portfolio

1. Select professional text, project links and licensed assets. Produce a sanitised, versioned copy with a content hash. Exclude local paths, account identifiers, private metadata and application secrets.
2. Preview against both [launch checklists](../technical/SYSTEM_STACK.md#launch-checklists). Check keyboard and mobile access, metadata, image rights, contact consent and deletion. The owner approves the exact artifact and [eligible destination](../technical/PROVIDERS.md#career-communications-and-public-site).
3. Publish only that hash with separate credentials. No approved host means local preview only. A purely static deployment can use an approved contact link. A form requires isolated contact storage and deletion controls before activation.
4. Verify the live revision and absence of private connections. On mismatch halt rollout, restore the previous approved artifact or take the site offline. A contact deletion affects the public store alone. Track rollback and deletion evidence independently.

The [module gates](../planning/EVALUATION.md#module-acceptance) and [boundary cases](../planning/TESTING.md#required-boundary-cases) apply to these workflows.

## Approved action

A proposal records its actor, target, inputs, effect, scope and expiry. An approval is bound to that version. Before execution the worker rechecks provider eligibility, current evidence, destination verification, permission, target version, remaining budget, and kill-switch state. Approvals for changes that have been edited, expired or revoked are invalid. Results record evidence of execution or a failure state. Trade and IPO recommendations stop at an owner-executed step outside the agent. On wake-up, discard any obsolete alert and link to the current report. A restored system starts paused and requires fresh authentication and reconciliation.

## External outage, quota or missing input

Use the last verified snapshot as history with its timestamp. Disable outputs whose freshness conditions fail. Preserve locally confirmed records. Surface unavailable source access or quota limits. Resume permitted work later or use a manual import.
