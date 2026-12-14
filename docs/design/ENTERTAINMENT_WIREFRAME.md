# Entertainment wireframe

**Design preview with fictional titles.** The links move between sample screens. Your collection and ratings stay wherever you keep them today.

## Entertainment home

| Collection | Saved picks | Recommendations |
|---|---|---|
| Browse your titles | 1 title to watch | Source-linked shortlist |
| [Open collection](#collection) | [Open saved pick](#pick-saved) | [View recommendation](#recommendation) |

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

[Preview how the next pick uses feedback](#recommendation-after-rating) · [Edit rating](#rate-after-watching) · [Back to collection](#collection)

## Recommendation

**The Quiet Crossing (2023)** · Illustrative card

| Detail | What the live card shows |
|---|---|
| Official runtime | 1h 42m · theatrical cut · official source link |
| Moctale | Sample combined score of 85% · direct link to the matched title |
| Wallpaper | Space for a verified original with a source link |
| Why it fits | A character-driven drama that fits the sample watchlist. |

[Save this pick](#pick-saved) · [Back to Entertainment](#entertainment-home)

## Pick saved

**The Quiet Crossing (2023)** is on your saved list. Its watch status is **Not watched**.

[Rate this pick after watching](#rate-saved-pick) · [Back to Entertainment](#entertainment-home)

## Rate saved pick

**The Quiet Crossing (2023)**

| Field | Example entry |
|---|---|
| Confirm I watched this | Check this when saving the rating |
| Score out of 10 | 7 |
| Comment · optional | The ending worked for me. |
| Recommendation fit · optional | Good pick |

[Confirm watched and save review](#saved-pick-review) · [Back to saved pick](#pick-saved)

## Saved pick review

**The Quiet Crossing (2023)** · Watched · **7/10**

Your review and recommendation fit are saved in the title history.

[Back to Entertainment](#entertainment-home)

## Recommendation after rating

**The Quiet Crossing (2023)** · Illustrative recommendation after the rating.

**Why it fits** · A restrained drama with the quieter pacing you liked in Paper Skies.

[See source details](#recommendation) · [Back to Entertainment](#entertainment-home)
