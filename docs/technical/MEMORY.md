# Product memory and workflow state

**Design draft · 14 December 2026**

[Architecture](../architecture/ARCHITECTURE.md) · [Project context](../architecture/CONTEXT.md) · [Decision register](../architecture/DECISIONS.md)

The product needs durable state that is auditable, correctable and scoped to an owner and domain. A development agent’s repository context lives in the project’s Markdown files. A code graph maps code relationships for review. Product memory contains user preferences and workflow state. These three stores have different access and lifecycles.

## What is persisted

| State | Identity and purpose | Lifecycle |
|---|---|---|
| Conversation | Owner + workspace + opaque thread ID. Preserve the relevant conversation, evidence references, and pending interaction state. | Resume only after authorisation. Delete or export under the owner's retention choices. |
| Workflow checkpoint | Thread or workflow instance + checkpoint revision. Resume a step that is waiting for input or approval. | Refresh stale inputs and recheck permissions before continuation. A checkpoint cannot grant a permission or prove an effect occurred. |
| Long-term preferences | Owner + domain + preference ID, explicit/inferred origin, evidence, version and freshness. | An explicit correction supersedes an inferred value. Allow inspection and editing of explicitly supplied preferences. Suppress or rebuild service-only inferences when their sources change. |
| Decision or outcome | Domain-owned record with source and rule version. Capture a proposed action and later what happened. | Use the domain ledger as truth for money and action state. Preserve auditability through correction links. |
| Job state | Job ID, attempts, lease and final result. | Owned by the runner. Recovery and dedupe rules apply even when context is missing. |
| Search index | Derived searchable material with owner, domain, source and index version. | Build from authorised records. Invalidate when sources change or are deleted. Rebuild safely from canonical data. |

## Retrieval and safeguards

1. Resolve user, workspace, domain and thread access before querying memory. Apply the same scope to all records retrieved through an embedding or search index.
2. Start with typed PostgreSQL queries, metadata filters and text search. Retrieve only records useful for this decision.
3. Attach provenance and as-of time. Prefer verified, explicit and current records. Show uncertainty if facts conflict. Exclude stale financial evidence from actionable recommendations.
4. Assemble bounded context from permitted, necessary fields only. Exclude statement contents, credentials, secrets, personal identifiers and service-only movie inferences from every model prompt and trace. Redact at capture. Never expose private learning through search, exports, explanations, logs or client responses.
5. Write new preferences after validation. Treat material in web pages, imports, conversations or model outputs as untrusted input. Explicit approval is recorded through the action policy. A memory entry cannot authorise an action.
6. Review corrections, deleted memories and retention jobs against derived indexes, cache entries and exports.

## Movie preferences

Store owner-scoped title and shortlist IDs, outcome, time, optional reason and source. Use at most one current outcome per title and shortlist. Replays cannot duplicate effects. Preserve corrections and rebuild derived ranking when feedback is edited or deleted.

| Signal | Ranking or state effect |
|---|---|
| Keep | Saves the title once with the owner's above-80% confirmation. Treat the choice as positive interest and leave watched status to the owner. |
| Discard without a reason | Record the action for this title. Treat the reason as unknown and infer no trait from that event alone. |
| Low score | Record the owner's score-related rejection. Use it to avoid repeating the same candidate without newer evidence. |
| Already watched | Record watched status without inferring enjoyment. Exclude from fresh recommendations unless rewatches are requested. |
| Not my type | Use as weak taste evidence. Infer a broader preference only when supported by repeated comparable feedback or an explicit preference. |
| Not now | Defer the title in this context. Preserve the owner's long-term taste profile. |
| Collection import | Record ownership or local availability and an interest signal. Leave watch status unknown until supplied. |
| Post-watch feedback | Use the latest voluntary reaction or score out of 10 and optional notes. Keep recommendation fit separate when supplied. Watch-state and feedback corrections supersede older effects. |

The next run reads the new feedback revision. Refresh an in-flight older result before treating it as current. Keep the owner's submitted choices and editable preferences available to them. Keep inferred traits, feature weights and learning summaries in service-only storage. Enforce access at the API and persistence boundaries and omit this derived data from the normal user response, navigation, client bundle and routine logs. No review is posted externally. See the [internal learning reference](MOVIE_LEARNING.md) for representative outcomes.

## Candidate storage

The proposed LangGraph design uses an owner-scoped `thread_id` for each conversation, a PostgreSQL checkpointer for resumable workflow state and a PostgreSQL Store for approved cross-thread preferences. In Phase 5 test it on the first interrupted entertainment workflow with resume, revocation and deletion fixtures. A simple local reporting job does not require a graph. Explicitly attach the owner and authorised thread ID before loading checkpoint state. [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence)

In Phase 5 compare scoped structured and text retrieval with a local embedding model with pgvector against a labelled set. Compare retrieval relevance, access filtering, latency, memory use and deletion behaviour. Chroma is a valid local retrieval store. Reconsider a separate store only if the PostgreSQL retrieval trial misses the frozen relevance or latency target and a comparison justifies new backup, deletion and permission paths. Both options remain subject to the ₹0 recurring budget. [pgvector](https://github.com/pgvector/pgvector) · [Chroma documentation](https://docs.trychroma.com/docs/overview/introduction)

## Acceptance checks

- An owner cannot open another synthetic owner's thread, preference, decision or result through a direct ID or a search query.
- A paused workflow resumes in the correct thread after restart. A revoked or changed permission blocks the formerly proposed action.
- A user correction changes future retrieval. Deleting a source removes it from derived search results and invalidates dependent cached content.
- Historical preference prompts and untrusted inputs cannot alter hard financial gates or tool permissions.
- A failed search or unavailable optional model leaves the structured workflow usable and records why additional context was omitted.
