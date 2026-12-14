# Product memory and workflow state

**Design draft · 14 December 2026**

[Architecture](../architecture/ARCHITECTURE.md) · [Project context](../architecture/CONTEXT.md) · [Decision register](../architecture/DECISIONS.md)

The product needs durable state that is auditable, correctable and scoped to an owner and domain. A development agent’s repository context lives in the project’s Markdown files. A code graph maps code relationships for review. Product memory contains user preferences and workflow state. These three stores have different access and lifecycles.

## What is persisted

| State | Identity and purpose | Lifecycle |
|---|---|---|
| Conversation | Owner + workspace + opaque thread ID. Preserve the relevant conversation, evidence references, and pending interaction state. | Resume only after authorisation. Delete or export under the owner's retention choices. |
| Workflow checkpoint | Thread or workflow instance + checkpoint revision. Resume a step that is waiting for input or approval. | Refresh stale inputs and recheck permissions before continuation. A checkpoint cannot grant a permission or prove an effect occurred. |
| Long-term preferences | Owner + domain + preference ID, explicit/inferred origin, evidence, version and freshness. | An explicit correction supersedes an inferred value. Allow inspection, deletion and revision. |
| Decision or outcome | Domain-owned record with source and rule version. Capture a proposed action and later what happened. | Use the domain ledger as truth for money and action state. Preserve auditability through correction links. |
| Job state | Job ID, attempts, lease and final result. | Owned by the runner. Recovery and dedupe rules apply even when context is missing. |
| Search index | Derived searchable material with owner, domain, source and index version. | Build from authorised records. Invalidate when sources change or are deleted. Rebuild safely from canonical data. |

## Retrieval and safeguards

1. Resolve user, workspace, domain and thread access before querying memory. Apply the same scope to all records retrieved through an embedding or search index.
2. Start with typed PostgreSQL queries, metadata filters and text search. Retrieve only records useful for this decision.
3. Attach provenance and as-of time. Prefer verified, explicit and current records. Show uncertainty if facts conflict. Exclude stale financial evidence from actionable recommendations.
4. Assemble bounded model context from the required fields. Raw bank statements, unnecessary identifiers, secrets and credentials stay out of model prompts and traces by default.
5. Write new preferences after validation. Treat material in web pages, imports, conversations or model outputs as untrusted input. Explicit approval is recorded through the action policy. A memory entry cannot authorise an action.
6. Review corrections, deleted memories and retention jobs against derived indexes, cache entries and exports.

## Movie preferences

Use the existing owner-scoped records. Record recommendation and shortlist IDs, title, timestamp, relevant decision context, choice and any voluntary explanation. Finalising a title adds it or reuses its existing private watchlist entry. Record watched status separately and link any review to the original recommendation and title. Make choice and review submissions safe to replay. Use at most one effective choice or pass per title and shortlist. Derive ranking from committed outcomes so a retry or a pass followed by finalisation cannot apply the same signal twice.

| Signal | How it affects ranking |
|---|---|
| Finalised pick | Positive choice evidence in the context of that shortlist. The title remains pending until watched. |
| Passed over | An explicit pass applies to that title only. A shown option left unchosen when the shortlist is finalised provides bounded contextual evidence. If no reason is given, record it as unknown. Unseen or unanswered options give no preference signal. |
| Collection import | A confirmed match provides local availability when detected and a bounded interest signal. Watch status is unknown until the owner supplies it. |
| Quick mark | Loved, Liked and Didn't like record watched status and a reaction. Not watched records status only. A later correction to Not watched withdraws active post-watch feedback until the owner reconfirms it. |
| Post-watch review | Store an optional score out of 10 and optional comments. Keep the voluntary good/bad verdict on recommendation fit separate when supplied. Apply the saved feedback to the next recommendation run and update ranking from supported traits such as pacing, tone or length. |
| Correction | Owner corrections supersede earlier inference. Preserve the corrected ranking across sessions and rebuild derived preference scores when feedback is corrected or deleted. |

Aggregate repeated patterns across different titles and comparable contexts before inferring a lasting preference. A single pass alone cannot establish why a title was discarded or disqualify a category. Keep inferred reasons labelled as hypotheses with supporting evidence. An explicit "too long tonight" applies to that viewing context. A clear "I dislike slow pacing" can guide future ranking as an explicit preference. Recheck hard evidence before using any learned ranking. Use one current title-level feedback record and reuse it for ranking so a quick reaction and score describe the same viewing preference. A saved feedback change invalidates any cached ranking that depends on it. Runs started after the save use the new revision. Before publishing a concurrent run, compare its feedback revision with the current revision. Refresh outdated results before treating them as current. Keep reviews and preference updates local. Entering a review has no effect on Moctale or another external account.

## Candidate storage

A PostgreSQL-backed LangGraph checkpointer and store are candidates if the project needs resumable graph workflows and cross-thread preference memory. A simple local reporting job does not require a graph. Explicitly attach the owner and authorised thread ID before loading checkpoint state. [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence)

If tests show structured and text retrieval miss useful results, evaluate a local embedding model with pgvector against a labelled set. Compare retrieval relevance, access filtering, latency, memory use and deletion behaviour. Chroma is a valid local retrieval store. Add it only when a measured retrieval or workload need merits a separate index, new backup and delete paths, and explicit access enforcement. Both options remain subject to the ₹0 recurring budget. [pgvector](https://github.com/pgvector/pgvector) · [Chroma documentation](https://docs.trychroma.com/docs/overview/introduction)

## Acceptance checks

- An owner cannot open another synthetic owner's thread, preference, decision or result through a direct ID or a search query.
- A paused workflow resumes in the correct thread after restart. A revoked or changed permission blocks the formerly proposed action.
- A user correction changes future retrieval. Deleting a source removes it from derived search results and invalidates dependent cached content.
- Historical preference prompts and untrusted inputs cannot alter hard financial gates or tool permissions.
- A failed search or unavailable optional model leaves the structured workflow usable and records why additional context was omitted.
