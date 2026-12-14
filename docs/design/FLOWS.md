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
2. A price touching the range during an eligible session is a signal to review. The owner records the actual fill through manual entry or import. Count the session after the recorded fill as holding day 1 using the exchange calendar. The fill date and price drive position-specific calculations.
3. Review open positions after each valid market close. A target range, adverse price level, or changed thesis can prompt an earlier exit recommendation. At the end of the estimated window, reassess and show **Hold**, **Reduce**, or **Exit** with the reason. A predefined time-based exit can trigger an exit recommendation. The owner decides and executes every trade. For longer-term positions, show a dated review and thesis conditions.
4. Display the data session and freshness with each decision. Use daily high and low for price-based exit checks starting with the first full trading session after the fill. The fill-session bar cannot establish a post-fill threshold hit. A completed eligible daily bar can show that a level was reached. When both thresholds were inside one bar, flag the event order as unknown. Gaps and ambiguous bars cannot establish an execution price, sequence, or fill.

## Expenses to investable cash

1. Expense analysis computes a versioned cash summary with as-of time, validity, currency, estimated available cash, and relevant obligations and reserves.
2. Investments checks the validity window and subtracts only its verified pending commitments whose amounts are not already included. Each reservation carries a unique reference, owner and expiry.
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
    Discover[Discover and match title]
    Resolve[Verify direct Moctale page and Meter]
    Gate{Verified Perfection plus Go For It above 80?}
    Hold[Keep awaiting verification or record ineligible]
    Taste[Check taste and known viewing history]
    Result{Suitable and new to owner?}
    Skip[Record reason]
    Evidence[Verify release year, version runtime and wallpaper]
    Ready{Card evidence complete?}
    Offer[Show shortlist with source links]
    Save[Save finalised pick to private watchlist]
    Pass[Record scoped pass outcome]
    Review[Accept voluntary post-watch feedback]
    Learn[Update future ranking]
    Discover --> Resolve --> Gate
    Gate -->|Pass| Taste --> Result
    Gate -->|Unknown or fail| Hold
    Result -->|No| Skip
    Result -->|Yes| Evidence --> Ready
    Ready -->|No| Hold
    Ready -->|Yes| Offer
    Offer -->|Finalise| Save --> Review --> Learn
    Save --> Learn
    Offer -->|Pass on one title| Pass --> Learn
    Save -->|Other shown titles| Pass
```

An explicitly watched title is excluded unless the owner requests rewatch suggestions. A confirmed collection import provides an interest signal and records local availability when detected. Ambiguous title or version matches go to verification. If too few movie cards qualify, show the smaller shortlist and identify the missing evidence. Finalising a title saves it once and leaves it pending until the owner confirms they watched it. Keep it and its review in history after viewing. Save to external destinations only within the owner's existing authorisation. Similar identity checks apply to music before writing to any authorised discovery playlist.

An explicit pass applies to that title only. Finalising the shortlist atomically saves the pick, records its selection, and records pass outcomes for the other shown titles. A prior explicit pass on an alternative counts once. If the owner changes their mind and selects a title they passed on, the selection supersedes the pass. Skip explanations and post-watch reviews are optional. There are no follow-up questions on ordinary passes and no recurring review prompts. If the owner volunteers feedback, keep what they actually said and apply the learning rules in [product memory](../technical/MEMORY.md#movie-preferences).

## Approved action

A proposal records its actor, target, inputs, effect, scope and expiry. An approval is bound to that version. Before execution the worker rechecks permission, target version, remaining budget, and kill-switch state. Approvals for changes that have been edited, expired or revoked are invalid. Results record evidence of execution or a failure state. Trade and IPO recommendations stop at an owner-executed step outside the agent.

## External outage, quota or missing input

Use the last verified snapshot as history with its timestamp. Disable outputs whose freshness conditions fail. Preserve locally confirmed records. If a free quota is reached, surface the state and queue permitted work for a later run or manual import. The workflow cannot choose a paid fallback autonomously.
