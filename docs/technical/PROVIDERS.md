# Provider register

**16 December 2026 · Private, single-owner, non-commercial laptop design · T-005**

[Access policy](TECHNICAL_REQUIREMENTS.md#provider-acceptance) · [Workflows](../design/FLOWS.md) · [Decision register](../architecture/DECISIONS.md)

This register carries forward the dated provider research. Evidence describes what the review could read. A source that has been checked for one purpose is not automatically authorised for another. No live adapter has been enabled.

| Evidence or status | Meaning |
|---|---|
| Read | The provider review reports direct access to an official source. Apply the stated scope and any restrictions. A pricing page establishes price only. |
| Index, Third party, Not read, Not checked | **Unconfirmed. No permission for collection, analysis or redistribution is established.** Keep the relevant adapter disabled. An ordinary owner-opened link never triggers a server fetch, preview, scraping or automatic ingestion. |
| Candidate | Specific use has supporting evidence. Confirm current terms, identity, access method, field rights, geography, caching, retention, quotas, owner choice and zero cost before activation. |
| Excluded or held | Terms, cost or an existing decision rule out this implementation. A proposed exception cannot enable it. |

Use synthetic fixtures while live access is unresolved. Save the exact terms URL, date, permitted operation and proof of coverage with each enabled source. Recheck on changed terms, expiration, unexpected response or a new use. Never send personal context to a public lookup. Respect provider limits and stop on access denial. The [pilot contract](TECHNICAL_REQUIREMENTS.md#pilot-input-contract) defines an internal format only.

## Stocks, IPOs and expenses

| Source | Evidence | Scope and safe path |
|---|---|---|
| [NSE website](https://www.nseindia.com/static/nse-terms-of-use) | Index | Unconfirmed. No scripted downloads. A daily owner download is a proposal. Verify that using its contents for local calculations is covered before import. |
| [NSE sharing policy](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/NSE_Data_Sharing%26Usage_Policy.pdf) and [non-display policy](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/Non_Display_Policy.pdf) | Index | Unconfirmed. Verify automated analysis, caching and licence obligations independently. A download button proves none of these. |
| [BSE website](https://bseindia.com/static/about/Terms_condition.htm), NSE/BSE IPO listings | Not read | Unconfirmed. Use no automatic collection. Require separately authorised dated evidence for issue terms. |
| Nifty Indices total-return history | Not read | Unconfirmed. Benchmark methodology does not grant data rights. Leave outcomes unavailable without permitted history. |
| SEBI offer documents | Not read | Unconfirmed. Verify the specific document and permitted uses before processing it. |
| Zerodha Kite Connect | Read | Held by D-019. Personal holdings access requires a broker session and excludes the necessary free price history. Paid data is outside the budget. |
| Upstox | Read, pricing only | Unconfirmed for historical coverage, retention and login. No broker route. |
| FYERS | Read | Held. Daily login and trading-purpose restrictions. No unattended or broker-independent data path assumed. |
| ICICI Direct Breeze | Read, partial | Unconfirmed for full use. Manual daily session requirement conflicts with the baseline. |
| Dhan | Read, platform terms only | Unconfirmed for data API cost and grant. No mining or scraping. |
| Owner bank, card, UPI and holding files | Existing local design | Accept only records the owner is entitled to process. Local preview, reconciliation and explicit confirmation. No broker or bank password. |
| Bank alerts, broker notes, IPO or job emails | Read for Gmail transport only | Held. No inbox access under D-042. A future approval must specify senders, fields, retention, local processing and separate content rights. Never book an email and its statement as two events. |
| Account Aggregators | Not checked | Unconfirmed. No integration. |

## Movies and cinema

| Source | Evidence | Scope and safe path |
|---|---|---|
| [Wikidata](https://www.wikidata.org/wiki/Wikidata:Licensing) | Read | Candidate for CC0 structured identity and year under D-039. Use a descriptive [User-Agent with reachable contact](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy). A public project contact page can qualify if reachable. A private repository URL cannot. Verify release region and edition independently. No image licence inferred. |
| [Moctale](https://www.moctale.in/terms-of-service) | Crawler file Read, terms Not read | Unconfirmed for automatic lookup, scoring and art reuse. Link to a verified title or owner-opened search. The owner confirms the strict score gate on Keep. |
| TMDB | Read | Excluded by D-030 and the AI-use restriction recorded in the source review. No title, score, metadata or artwork ingestion. |
| [Netflix Tudum](https://www.netflix.com/TermsOfUse) | Read | No automatic collection. A person may open a link. No automated Top 10 or release feed. |
| CBFC certificates and e-Cinepramaan | Read in part, portal unavailable | Unconfirmed for bulk use. Owner may check a matching certificate manually. No circumvention or assumption that a certificate identifies a different cut. |
| BookMyShow and PVR INOX | Not read | Unconfirmed. Links only. Owner enters dated details if available. |
| District | Read, partial | Live showtime or price feed unconfirmed. Link to the relevant booking page. No background polling or automatic booking. |

## Music

| Source | Evidence | Scope and safe path |
|---|---|---|
| [Spotify Developer Policy](https://developer.spotify.com/policy) | Read | Exclude the agent integration. The policy effective 7 January 2027 explicitly restricts agents and assistants. Do not infer permission for export-based analysis. |
| [YouTube playlist inserts](https://developers.google.com/youtube/v3/docs/playlistItems/insert) | Read | Candidate only for an explicitly chosen target under OAuth, applicable [privacy requirements](https://developers.google.com/youtube/terms/developer-policies), quota and a permitted write channel. No inferred watch-history access. No write before approval. |
| Last.fm | Not read | Unconfirmed. No collection. |
| [MusicBrainz](https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting) | Read for rate only, licence Not read | Unconfirmed data rights. One request per second and a contact-bearing client identifier do not grant use. |
| ListenBrainz | Read for interface only | Licence unconfirmed. Token and rate information alone cannot enable it. |

Until a music source is selected, keep a manual local recording list and explicit reactions. Check personal exports separately. Do not silently switch providers or write playlists.

## Shopping and technology

| Source | Evidence | Scope and safe path |
|---|---|---|
| Reddit | Not read, Third party | Unconfirmed. No API, scraping or assumed quota. Owner-opened references can prompt independent verification. |
| Amazon.in and replacement API claims | Read for affiliate eligibility, Index for replacement | Replacement and access unconfirmed. No affiliate integration or automatic pricing. |
| Flipkart | Read | Affiliate-only path held. Account eligibility and intended use unconfirmed. Owner-pasted links and manually confirmed quotes only. |
| [Hacker News API](https://github.com/HackerNews/API) | Read | Candidate for discovery. Use bounded requests and link to original evidence. Community discussion cannot verify a vulnerability or release. |
| [GitHub REST API](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) | Read | Candidate for public release metadata. Prefer unauthenticated reads within the documented allowance, respect response headers and do not ingest private repository data. |
| [arXiv API](https://info.arxiv.org/help/api/tou.html) | Read | Candidate for technology metadata only. Space requests by at least three seconds, observe current terms and exclude full text by default. |
| [OSV](https://osv.dev/docs/) | Read | Candidate for advisories. Check each source licence and affected versions. Exclude unsupported reuse and derivatives. |
| NVD | Not read | Unconfirmed. No automated ingestion. |

## Career, communications and public site

| Source | Evidence | Scope and safe path |
|---|---|---|
| [Adzuna](https://developer.adzuna.com/overview) | Read | Personal job-search candidate with a free key. India coverage, attribution, quotas and permitted retention must be confirmed. |
| [Greenhouse](https://developer.greenhouse.io/job-board.html) and [Lever](https://github.com/lever/postings-api) | Read | Candidates for published openings on selected employer boards. Confirm each board and terms. Public read access grants no CV submission permission. |
| LinkedIn | Read | Exclude automated collection. No scripted login, scraping or submissions. |
| Naukri | Not read | Unconfirmed. Owner-opened links only. |
| [Gmail sending](https://support.google.com/mail/answer/22839) and [app passwords](https://support.google.com/accounts/answer/185833) | Read | D-042 allows verified owner alerts only. Recheck limits, credential scope, revocation and redaction. No email to any other recipient under this exception. |
| [Gmail IMAP](https://support.google.com/mail/answer/7126229) | Read | Technical access does not extend D-042. Inbox reading remains disabled. A separate data-minimisation review is required before any future grant. |
| [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) | Read, applicability inferred | Potential static personal site only. D-042 covers code and checks. Hosting requires an explicit exception, eligible repository plan and approved artifact. No automatic publication. |
| Codeberg Pages | Read | Excluded for the proposed workflow under the usage and licensing limits identified in the review. |

Before enabling a provider, add an integration test using approved public examples or original fixtures. Exercise stale data, quota exhaustion, permission withdrawal and a changed schema. A provider that fails its checks reverts to the named local or manual path.
