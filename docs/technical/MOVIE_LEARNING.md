# What I learned

Internal design reference with fictional evidence. Used by the ranking workflow. Keep this view out of app navigation and client responses. Owners can still edit or remove their submitted feedback.

| Sample event | What the service retains | Effect on the next run |
|---|---|---|
| Kept a quiet drama | Owner choice and Moctale confirmation | Positive evidence for that title. Broader preferences require supporting evidence. |
| Discarded because of Low score | Title, source and reason | Avoid resurfacing the same candidate without newer evidence. |
| Discarded as Already watched | Confirmed watch status | Exclude from fresh suggestions. |
| Discarded as Not my type | Context and weak taste evidence | Compare against other decisions before changing durable preferences. |
| Discarded as Not now | Context and deferral | Leave long-term preferences intact. |
| Discarded without a reason | Outcome with unknown reason | Prevent repeats without making up a reason. |
| Rated 8/10 and praised slower pacing | Explicit title feedback and reason | Consider slower pacing when ranking otherwise suitable titles. |

Use the [memory rules](MEMORY.md#movie-preferences) for scope, correction and invalidation. The numeric Moctale threshold applies to Keep independently of ranking.
