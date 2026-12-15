# Entertainment wireframe

**Design preview.** Collection entries are fictional. Shortlist titles and Moctale links are real examples. Taste matches and outcomes are illustrative. Each action opens a sample state.

## Entertainment home

| Collection | Saved picks | Recommendations |
|---|---|---|
| Browse your titles | 1 title to watch | Taste-matched shortlist |
| [Open collection](#collection) | [Open saved pick](#pick-saved) | [View shortlist](#recommendations) |

[Choose movie and show folder](#choose-folder) · [Paste a list](#paste-a-list)

## Choose folder

| Folder | Discovery | Action |
|---|---|---|
| Movies and Shows · sample folder | New names discovered while the laptop is running. Missed scans catch up on startup. | [Connect this folder](#review-matches) |

The app reads names only. [Back to Entertainment](#entertainment-home)

## Paste a list

Paste a title per line. Add a release year in parentheses if you know it.

> Paper Skies (2024)
>
> The Lantern Room (2022)

You can also paste a CSV with [existing ratings and comments](../technical/TECHNICAL_REQUIREMENTS.md#local-media-collection).

[Preview pasted list](#review-pasted-list) · [Back to Entertainment](#entertainment-home)

## Review pasted list

| Pasted title | Recognised title | Type | Status |
|---|---|---|---|
| Paper Skies (2024) | Paper Skies (2024) | Movie | Ready |
| The Lantern Room (2022) | The Lantern Room (2022) | Show | Ready |

[Save confirmed titles](#pasted-collection) · [Edit list](#paste-a-list)

## Pasted collection

| Title | Source | Watch status |
|---|---|---|
| [Paper Skies (2024)](#title-details) | Pasted list | Unknown |
| The Lantern Room (2022) | Pasted list | Unknown |

[Connect a folder](#choose-folder) · [Back to Entertainment](#entertainment-home)

## Review matches

| Original name | Recognised title | Type | Status |
|---|---|---|---|
| Paper.Skies.2024.mkv | Paper Skies (2024) | Movie | Ready |
| The.Lantern.Room.S01E01.mkv | The Lantern Room (2014) | Show | [Correct match](#correct-match) |

[Save resolved titles only](#partially-saved-collection) · [Back to Entertainment](#entertainment-home)

## Correct match

| Field | Suggested | Owner correction |
|---|---|---|
| Title | The Lantern Room | The Lantern Room |
| Release year | 2014 | 2022 |
| Type | Show | Show |

[Apply correction](#review-corrected-matches) · [Leave this title for later](#review-matches)

## Review corrected matches

| Original name | Recognised title | Type | Status |
|---|---|---|---|
| Paper.Skies.2024.mkv | Paper Skies (2024) | Movie | Ready |
| The.Lantern.Room.S01E01.mkv | The Lantern Room (2022) | Show | Corrected |

[Save confirmed titles](#collection) · [Edit correction](#correct-match)

## Partially saved collection

| Title | Status |
|---|---|
| [Paper Skies (2024)](#title-details) | Saved · watch status unknown |
| The Lantern Room | Awaiting your correction |

[Correct the remaining match](#correct-match) · [Back to Entertainment](#entertainment-home)

## Collection

| Title | Availability | Watch status |
|---|---|---|
| [Paper Skies (2024)](#title-details) | In collection | Unknown |
| The Lantern Room (2022) | In collection | Unknown |

[View connected folder](#connected-folder) · [Back to Entertainment](#entertainment-home)

## Connected folder

| Folder | Latest completed scan | New names |
|---|---|---|
| Movies and Shows · sample folder | Today, 6:00 PM | [Review new downloads](#review-new-downloads) |

[Scan now](#review-new-downloads) · [Disconnect folder](#folder-disconnected) · [Back to collection](#collection)

## Review new downloads

| Original name | Recognised title | Type | Status |
|---|---|---|---|
| Night.Ferry.2025.mkv | Night Ferry (2015) | Movie | [Correct match](#correct-new-download) |

[Keep this match in review](#connected-folder)

## Correct new download

| Field | Suggested | Owner correction |
|---|---|---|
| Title | Night Ferry | Night Ferry |
| Release year | 2015 | 2025 |

[Save corrected match](#updated-collection) · [Return to review](#review-new-downloads)

## Updated collection

| Title | Watch status |
|---|---|
| [Paper Skies (2024)](#title-details) | Unknown |
| The Lantern Room (2022) | Unknown |
| Night Ferry (2025) | Unknown |

[Back to Entertainment](#entertainment-home)

## Folder disconnected

Automatic discovery is off for this folder. Saved titles, marks and ratings remain available.

[Back to collection](#collection) · [Choose another folder](#choose-folder)

## Title details

**Paper Skies (2024)** · Sample collection title

| Watch status | Score | Comment |
|---|---|---|
| Unknown | Unrated | Optional |

[Loved](#mark-saved) · [Liked](#mark-saved) · [Didn't like](#mark-saved) · [Not watched](#not-watched) · [Rate after watching](#rate-after-watching)

[Back to collection](#collection)

## Mark saved

The chosen reaction is saved and also records the title as watched.

[Rate the title](#rate-after-watching) · [Back to collection](#collection)

## Not watched

The title is marked Not watched. This status alone does not affect taste ranking.

[Back to collection](#collection)

## Rate after watching

| Field | Example entry |
|---|---|
| Confirm I watched this | Check this when saving the rating |
| Score out of 10 | 8 |
| Comment · optional | I liked the quieter pacing and the ending. |

[Confirm watched and save rating](#rating-saved) · [Cancel](#title-details)

## Rating saved

**8/10 saved.** The next recommendation run uses your updated feedback.

[View recommendations after rating](#recommendations-after-rating) · [Edit rating](#rate-after-watching) · [Back to collection](#collection)

## Recommendations

Check the Moctale Meter before choosing **Keep**. Keep confirms **Perfection + Go For It is above 80%**.

| Movie | Why it fits this sample | Score | Details | Actions |
|---|---|---|---|---|
| '96 (2018) | Quiet, character-led romance | Score not checked | Runtime unavailable | [Moctale](https://www.moctale.in/content/96-2018), [Keep](#pick-saved), [Discard](#discard-quiet-drama) |
| Searching (2018) | A tightly paced mystery told through screens | Score not checked | Wallpaper unavailable | [Moctale](https://www.moctale.in/content/searching-2018), [Keep](#searching-saved), [Discard](#discard-searching) |
| The Lost Bus (2025) | A grounded survival thriller | Score not checked | Runtime and wallpaper unavailable | [Moctale](https://www.moctale.in/content/the-lost-bus-2025), [Keep](#the-lost-bus-saved), [Discard](#discard-lost-bus) |

[Back to Entertainment](#entertainment-home)

## Discard Quiet Drama

**'96 (2018)**. Choose an optional reason.

[Low score](#discard-quiet-drama-saved) · [Already watched](#discard-quiet-drama-saved) · [Not my type](#discard-quiet-drama-saved) · [Not now](#discard-quiet-drama-saved)

[Discard without a reason](#discard-quiet-drama-saved) · [Cancel](#recommendations)

## Discard Quiet Drama saved

**'96 (2018)** was discarded. Your remaining picks are available below.

| Remaining movie | Actions |
|---|---|
| Searching (2018) | [Keep](#searching-saved), [Discard](#discard-searching) |
| The Lost Bus (2025) | [Keep](#the-lost-bus-saved), [Discard](#discard-lost-bus) |

[Back to Entertainment](#entertainment-home)

## Discard Searching

**Searching (2018)**. Choose an optional reason.

[Low score](#discard-searching-saved) · [Already watched](#discard-searching-saved) · [Not my type](#discard-searching-saved) · [Not now](#discard-searching-saved)

[Discard without a reason](#discard-searching-saved) · [Cancel](#recommendations)

## Discard Searching saved

**Searching (2018)** was discarded. Your remaining picks are available below.

| Remaining movie | Actions |
|---|---|
| '96 (2018) | [Keep](#pick-saved), [Discard](#discard-quiet-drama) |
| The Lost Bus (2025) | [Keep](#the-lost-bus-saved), [Discard](#discard-lost-bus) |

[Back to Entertainment](#entertainment-home)

## Discard Lost Bus

**The Lost Bus (2025)**. Choose an optional reason.

[Low score](#discard-lost-bus-saved) · [Already watched](#discard-lost-bus-saved) · [Not my type](#discard-lost-bus-saved) · [Not now](#discard-lost-bus-saved)

[Discard without a reason](#discard-lost-bus-saved) · [Cancel](#recommendations)

## Discard Lost Bus saved

**The Lost Bus (2025)** was discarded. Your remaining picks are available below.

| Remaining movie | Actions |
|---|---|
| '96 (2018) | [Keep](#pick-saved), [Discard](#discard-quiet-drama) |
| Searching (2018) | [Keep](#searching-saved), [Discard](#discard-searching) |

[Back to Entertainment](#entertainment-home)

## Pick saved

**'96 (2018)** is on your saved list. **You confirmed the Moctale score is above 80%.** Watch status is **Not watched**.

[Rate this pick after watching](#rate-saved-pick) · [Back to shortlist](#recommendations)

## Searching saved

**Searching (2018)** is on your saved list. **You confirmed the Moctale score is above 80%.** Watch status is **Not watched**.

[Back to shortlist](#recommendations)

## The Lost Bus saved

**The Lost Bus (2025)** is on your saved list. **You confirmed the Moctale score is above 80%.** Watch status is **Not watched**.

[Back to shortlist](#recommendations)

## Rate saved pick

**'96 (2018)**

| Field | Example entry |
|---|---|
| Confirm I watched this | Check this when saving the rating |
| Score out of 10 | 7 |
| Comment · optional | The ending worked for me. |
| Recommendation fit · optional | Good pick |

[Confirm watched and save review](#saved-pick-review) · [Back to saved pick](#pick-saved)

## Saved pick review

**'96 (2018)** · Watched · **7/10**

Your review and recommendation fit are saved in the title history.

[Back to Entertainment](#entertainment-home)

## Recommendations after rating

**'96 (2018)** moves to the top of this sample shortlist after the rating for Paper Skies. The sample prioritises its quieter pacing.

[Review the taste-matched shortlist](#recommendations) · [Back to Entertainment](#entertainment-home)
