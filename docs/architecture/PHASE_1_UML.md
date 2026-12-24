# Phase 1 diagrams

These diagrams describe the synthetic local foundation and the platform’s use cases. The [API](../technical/API_CONTRACTS.md), [security](../technical/SECURITY.md) and [data dictionary](../technical/FOUNDATION_SCHEMA.md) define implementation contracts. The Mermaid blocks are the versioned source. Use draw.io for the UML visual mirror after the source review. Use Figma for responsive screen design.

## Sequence diagrams

### First-owner enrolment on the laptop

```mermaid
sequenceDiagram
    actor Owner
    participant Setup as Local setup operator flow
    participant Secrets as Protected secret store
    participant Identity as Restricted identity store
    Owner->>Setup: Present setup secret, approved mailbox proof and chosen password
    Setup->>Identity: Check local authority, mailbox policy, unused setup and rate limits
    alt Setup closed, mailbox unverified or input refused
        Setup-->>Owner: Safe refusal. Create no account or factor
    else Eligible setup
        Setup->>Secrets: Stage fresh TOTP secret bound to this setup attempt
        Setup-->>Owner: Display credential QR in the protected setup flow
        opt Owner requests a new QR
            Setup->>Secrets: Invalidate prior attempt and stage a fresh secret
            Setup-->>Owner: Display fresh QR. Preserve retry limits
        end
        Owner->>Setup: Confirm with first authenticator code
        Setup->>Secrets: Resolve the staged secret for this attempt only
        Setup->>Identity: Recheck attempt, expiry and limits. Verify the code and unused time step
        alt Invalid, replaced, expired or already used
            Setup-->>Owner: Refuse activation. Expire or retry within limits
        else Valid proof
            Setup->>Identity: Atomically close setup, activate owner, bind factor, consume step and save recovery hashes
            Setup-->>Owner: Show recovery codes once. Continue to ordinary sign-in
        end
    end
```

Persist aggregate failure limits through restarts. Remove abandoned staged secrets. The local setup flow returns no app session and sends no email. Test with isolated synthetic setup fixtures. [Enrolment contract](../technical/SECURITY.md#account-enrolment-and-mailbox-admission) · [Boundary cases](../planning/TESTING.md#required-boundary-cases)

### Sign-in, TOTP and scoped transaction

```mermaid
sequenceDiagram
    actor Owner
    participant API as FastAPI session manager
    participant Identity as Restricted identity store
    participant Secrets as OS secret store
    participant DB as PostgreSQL binder and RLS
    Owner->>API: POST /v1/auth/login with password and pre-session proof
    API->>API: Check Host, Origin, pre-session token and limits
    API->>Identity: Verify password and rate-limit window
    alt Invalid login, proof or rate limit
        API-->>Owner: Generic authentication failure or 429
    else Valid password
        Identity-->>API: Five-minute challenge bound to pre-session
        API-->>Owner: Second factor required
        Owner->>API: POST /v1/auth/verify with challenge and TOTP
        API->>Secrets: Resolve factor reference for verification
        API->>Identity: Lock challenge and factor. Check expiry, tries and TOTP step
        alt Invalid, expired or replayed factor
            Identity-->>API: Reject and account for failure
            API-->>Owner: Generic failure. Issue no session
        else Valid factor
            Identity-->>API: Consume challenge and step. Persist new token digest atomically
            API-->>Owner: Opaque Secure HttpOnly SameSite Strict host-only cookie
            Owner->>API: Request private record with session cookie
            API->>Identity: Validate active session, generation, membership and role
            alt Session or authorisation denied
                API-->>Owner: Disclosure-safe 401, 403 or 404
            else Authorised request
                API->>DB: BEGIN. Bind verified proof, owner and workspace
                DB->>DB: Register backend and transaction ID. Set transaction-local selectors
                API->>DB: Execute the scoped use case under forced RLS
                alt Binder rejects, target out of scope or write fails
                    DB-->>API: Refuse access. Roll back failed write
                    API-->>Owner: Safe error. Hide existence of out-of-scope IDs
                else Allowed operation
                    DB-->>API: COMMIT scoped result
                    API-->>Owner: Return permitted projection
                end
            end
        end
    end
```

The cookie has Path=/ and no Domain or persistent expiry. The server enforces 30 idle minutes and 12 absolute hours. Recheck the synchroniser token and Origin for mutations. Commit and rollback both end the binding’s authority on the connection. [Session contract](../technical/SECURITY.md#session-manager-and-token-boundaries) · [Scope contract](../technical/DATABASE_DESIGN.md#transaction-scope)

### Import, preview, confirmation and replay

```mermaid
sequenceDiagram
    actor Owner
    participant API as FastAPI import routes
    participant Parser as Bounded parser and schema
    participant DB as Scoped PostgreSQL
    Owner->>API: POST /v1/imports with source, schema, input and idempotency key
    API->>DB: Recheck owner, source rights and create request identity
    API->>Parser: Resolve permitted handle or bounded file. Validate schema
    alt Source, handle or file rejected
        Parser-->>API: Safe reason and location when available
        API-->>Owner: Reject input or show non-confirmable preview errors
    else Preview available
        Parser-->>API: Valid proposals plus rejected, duplicate or ambiguous items
        API->>DB: Save preview revision and reasons
        API-->>Owner: 201 batch, revision and counts
        Owner->>API: GET preview or PATCH correction with If-Match
        API->>DB: Scope read or apply validated correction to new revision
        DB-->>API: Return scoped preview and current revision
        API-->>Owner: Show preview and current revision
    end
    Owner->>API: POST confirm with preview revision and idempotency key
    API->>DB: BEGIN scoped transaction. Lock batch and check current authority
    alt Matching prior receipt and still permitted
        DB-->>API: Original result. Do not consume rows or enqueue again
        API-->>Owner: Return original receipt
    else Changed key inputs, stale revision or unresolved conflict
        DB-->>API: Reject and preserve canonical records
        API-->>Owner: Safe conflict or validation result
    else Current confirmable revision
        API->>DB: Write scoped facts, confirmation receipt and follow-up job together
        DB-->>API: COMMIT one result
        API-->>Owner: 201 receipt, committed counts and job ID
    end
```

Check a still-authorised matching receipt before rejecting a stale precondition. A lost response is resolved by replay. Phase 1 exercises synthetic data. Domain-specific partial media confirmation belongs to its later phase. [Pilot import contract](../technical/API_CONTRACTS.md#pilot-request-contract) · [Schema and previews](../technical/FOUNDATION_SCHEMA.md#imports-evidence-and-jobs)

### Job claim, bind and fenced publication

```mermaid
sequenceDiagram
    participant Scheduler as Windows scheduler and runner
    participant Claim as Restricted PostgreSQL claim routine
    participant Worker as Scoped worker
    participant DB as PostgreSQL binder and domain rows
    Scheduler->>Claim: Execute due schedule and claim one eligible job
    Claim->>Claim: Lock one row with SKIP LOCKED in due order
    alt No eligible job
        Claim-->>Scheduler: No work
    else Claim succeeds
        Claim-->>Scheduler: Commit Running, increment token and attempts, set 60 s lease
        Scheduler->>Worker: Pass authenticated short-lived lease capability
        Worker->>DB: BEGIN. Bind actual capability, grant or principal and current scope
        alt Authority, lease or attempt budget fails
            DB-->>Worker: Reject or enter controlled recovery. No business publication
        else Start accepted
            Worker->>DB: Record attempt and load allowed input revisions
            Worker->>Worker: Compute outside transaction. Renew active lease every 20 s
            Worker->>DB: Bind again and lock job/control for final write
            DB->>DB: Recheck token and lease using clock_timestamp after lock
            alt Lease elapsed, token stale or authority revoked
                DB-->>Worker: Publish zero rows. Reject late renewal or result
                Scheduler->>Claim: Recover expired work under current budget and authority
            else Input or policy revision superseded
                DB-->>Worker: Withhold stale result. Mark superseded or reevaluate
            else Fence and input revisions still valid
                Worker->>DB: Commit result, outbox and Done atomically
                DB-->>Worker: One durable result for the occurrence
            end
        end
    end
```

The claim routine sees metadata only. A job ID alone grants no authority. Expired final attempts enter recovery without rerunning the business work. The claim routine takes due `retry_wait` jobs directly to `running`. [Job state](SYSTEM_DESIGN.md#scheduling-and-recovery) · [Scheduler roles and fence](../technical/DATABASE_DESIGN.md#scheduler-access-under-forced-rls)

### Outbox delivery, retry and reconciliation

```mermaid
sequenceDiagram
    participant Worker as Scoped publisher
    participant DB as PostgreSQL outbox and delivery
    participant Dispatch as Delivery runner
    participant Sink as Phase 1 local test sink
    Worker->>DB: Commit result and unique outbox intent
    Dispatch->>DB: Lock due pending intent with SKIP LOCKED and recheck scope and generations
    alt Stale, expired, stopped or denied
        DB-->>Dispatch: Suppress effect. Record reason
    else Eligible intent
        Dispatch->>DB: Insert released attempt and mark outbox released. COMMIT
        Dispatch->>Sink: Send once with attempt_key outside the transaction
        alt Confirmed receipt
            Sink-->>Dispatch: Receipt for attempt_key
            Dispatch->>DB: Mark attempt and intent delivered
        else Proven no effect and retryable
            Dispatch->>DB: Mark attempt failed and defer intent within retry budget
        else Ambiguous outcome or restart without outcome
            Dispatch->>DB: Mark attempt and intent unknown. Block automatic resend
            Dispatch->>Sink: Look up existing outcome by attempt_key
            Dispatch->>DB: Reconcile only with proof. Otherwise keep unknown
        end
    end
```

Phase 1 uses a local test sink. The independent journal gate is mandatory for later external releases. A known terminal failure or exhausted budget closes the retry path. An ambiguous outcome is never converted to a known failure merely because time passed. [Delivery policy](../technical/SECURITY.md#file-model-and-delivery-policy) · [Journal requirements](../technical/SECURITY.md#deletion-and-restore)

### Encrypted backup and quarantined restore

```mermaid
sequenceDiagram
    actor Operator as Local operator
    participant Backup as Backup runner
    participant Store as PostgreSQL and protected files
    participant Journal as Independent journal and checkpoint
    participant Vault as Encrypted backup storage
    participant Restore as Quarantined restore
    Operator->>Backup: Run backup with separate operator credentials
    Backup->>Store: Capture consistent DB export and immutable object manifest
    Backup->>Journal: Record snapshot journal checkpoint
    Backup->>Vault: Stream encrypted snapshot with pinned public recipient
    Operator->>Restore: Block ingress and automation. Provide independent recovery identity
    Restore->>Vault: Decrypt and open snapshot in isolation
    Restore->>Journal: Check continuity and independent latest checkpoint
    Restore->>Store: Verify restored schema, roles, RLS and object checksums
    alt Identity, manifest, checkpoint or journal proof fails
        Restore-->>Operator: Keep offline. Report failed boundary
    else Proof valid
        Restore->>Restore: Replay later deletions and revocations. Discard restored sessions, grants and leases
        Restore->>Restore: Rotate recovery generations and reconcile outbox against journal
        alt Effect outcome or restored scope remains unprovable
            Restore-->>Operator: Quarantine disputed effects. Keep affected paths blocked
        else Restore checks pass
            Operator->>Restore: Verify owner and re-enrol. Re-authorise required sources and destinations
            Restore-->>Operator: Enable verified reads, then eligible runner work
        end
    end
```

Recovery also discards one-time credentials and approvals. Check both the reference fixture’s four-hour restore target and the failure cases, including an otherwise valid but truncated journal. Key custody is an owner decision. [Backup design](../technical/SECURITY.md#local-network-and-key-custody) · [Restore protocol](../technical/SECURITY.md#deletion-and-restore)

## State diagrams

The labels describe observable lifecycle states. The diagrams do not set a database enum or add persisted states. Retain the existing [job lifecycle](SYSTEM_DESIGN.md#scheduling-and-recovery).

### Session lifecycle

```mermaid
stateDiagram-v2
    [*] --> Unauthenticated
    Unauthenticated --> Challenged: Valid password and pre-session proof
    Challenged --> Unauthenticated: Expired challenge or attempt limit reached
    Challenged --> Active: Consume challenge and factor step
    Active --> Expired: Idle or absolute limit
    Active --> Revoked: Explicit invalidation
    Expired --> [*]
    Revoked --> [*]
```

Failed factor attempts keep the challenge open only within the allowed attempt and time limits. This diagram starts with an active account that has already completed [private enrolment and authenticator proof](../technical/SECURITY.md#account-enrolment-and-mailbox-admission). Authorised activity advances the 30-minute idle window within the 12-hour absolute limit. Rotation revokes the former handle and issues a separate session. Logout, recovery, membership removal and account disable also revoke sessions. Privileged commands require fresh two-factor verification within five minutes. [Session manager](../technical/SECURITY.md#session-manager-and-token-boundaries)

### Import batch lifecycle

```mermaid
stateDiagram-v2
    [*] --> Received
    Received --> Rejected: File or source fails required checks
    Received --> Preview: Save validated rows and non-confirmable error records
    Preview --> Preview: Apply validated correction
    Preview --> Confirmed: Commit revision, receipt and job
    Confirmed --> Confirmed: Same authorised intent returns receipt
    Preview --> Abandoned: Retention cutoff
    Rejected --> [*]
    Abandoned --> [*]
```

A correction advances the preview revision. A stale confirmation or unresolved conflict leaves the preview in review. Retention values remain proposed. Phase 5 may leave a new preview revision for unresolved media after a partial confirmation. [Import contracts](../technical/API_CONTRACTS.md#pilot-request-contract) · [Preview retention](../technical/SECURITY.md#deletion-and-restore)

### Outbox and delivery lifecycle

```mermaid
stateDiagram-v2
    [*] --> Pending: Publish result and outbox atomically
    Pending --> Suppressed: Expired, stale, revoked or stopped
    Pending --> Released: Lock due row and commit one released attempt
    Released --> Delivered: Confirmed receipt
    Released --> Pending: Proven retryable failure. Set a future due time
    Released --> Failed: Proven terminal failure or retry budget exhausted
    Released --> Unknown: Ambiguous outcome or restart with no recorded result
    Unknown --> Delivered: Reconciliation proves effect
    Unknown --> Pending: Reconciliation proves no effect and retry is allowed
    Delivered --> [*]
    Suppressed --> [*]
    Failed --> [*]
```

The outbox identifies the business intent. Delivery tracks each attempt. Reconcile an unknown local attempt by `attempt_key`. Unknown attempts are ineligible for automatic resend. Phase 2 adds the external preparation, journal-blocked and quarantine paths. [Stored states](../technical/FOUNDATION_SCHEMA.md#phase-1-local-delivery) · [External delivery policy](../technical/SECURITY.md#file-model-and-delivery-policy)

## Phase 1 entity relationships

The two views cover all 26 Phase 1 tables. Boxes list the keys and invariants needed to read each view. The [dictionary](../technical/FOUNDATION_SCHEMA.md#reading-the-tables) lists the complete columns, indexes and constraints. Every scoped table also carries the same `(owner_id, workspace_id)` foreign key to `identity.workspace(owner_id, id)` and scoped composite keys. That shared relationship applies to all **S** tables in both views. **I** tables are restricted identity infrastructure. **R** is shared versioned configuration. Dashed relationships use independent row identities. Cross-view references appear as name-only nodes. Opaque handles and typed references are resolved by their owning service.

### Identity and control ER

```mermaid
erDiagram
    account["identity.account · I"] {
        uuid id PK
        text login UK
        bigint credential_generation
    }
    workspace["identity.workspace · I"] {
        uuid id PK
        uuid owner_id FK
        boolean finance_home
    }
    membership["identity.membership · S"] {
        uuid id PK
        uuid principal_id FK
        text role
        text state
    }
    setting["identity.owner_setting · S"] {
        uuid id PK
        uuid owner_id FK,UK
        bigint revision
    }
    factor["identity.factor · I"] {
        uuid id PK
        uuid account_id FK
        bigint last_step
    }
    challenge["identity.challenge · I"] {
        uuid id PK
        uuid account_id FK
        bytea token_hash UK
        timestamptz expires_at
    }
    session["identity.session · I"] {
        uuid id PK
        uuid account_id FK
        bytea token_hash UK
        bigint generation
    }
    scope["identity.transaction_scope · S"] {
        uuid id PK
        integer backend_pid
        xid8 transaction_id
        uuid principal_id FK
        uuid session_id FK
        uuid job_id FK
    }
    control["policy.control · S"] {
        uuid id PK
        bigint kill_generation
        bigint privacy_generation
        bigint authority_generation
    }
    grant["policy.grant · S"] {
        uuid id PK
        uuid principal_id FK
        text service_key
        uuid target_ref
    }
    privacyRequest["privacy.request · S"] {
        uuid id PK
        uuid actor_id FK
        uuid job_id FK
        text state
    }
    deletion["privacy.deletion_record · S"] {
        uuid id PK
        uuid request_id FK
        bigint journal_seq UK
    }
    rule["decision.rule_version · R"] {
        uuid id PK
        text domain
        text name
        bigint revision
    }
    job["runtime.job · cross-view"]
    account ||..o{ workspace : owns
    account ||..o{ membership : principal
    workspace ||..o{ membership : scopes
    workspace ||..o| setting : financeHome
    workspace ||..o| control : scopeControl
    account ||..o{ factor : enrols
    account ||..o{ challenge : authenticates
    account ||..o{ session : holds
    account |o..o{ scope : principalProof
    session |o..o{ scope : sessionProof
    job |o..o{ scope : leaseProof
    account |o..o{ grant : optionalGrantee
    account ||..o{ privacyRequest : actor
    job |o..o{ privacyRequest : optionalJob
    privacyRequest ||..o{ deletion : records
```

Scope requires exactly one of `session_id` or `job_id`. A session binding requires the matching principal. A grant names one principal or service. `decision.rule_version` is standalone in Phase 1 and gains typed consumers in later phases.

### Imports, evidence and jobs ER

```mermaid
erDiagram
    source["ingest.source · S"] {
        uuid id PK
        text provider
        text purpose
        bigint rights_revision
    }
    artifact["ingest.artifact · S"] {
        uuid id PK
        uuid source_id FK
        uuid object_ref UK
        bytea content_hash
    }
    batch["ingest.batch · S"] {
        uuid id PK
        uuid source_id FK
        uuid artifact_id FK
        uuid actor_id FK
        bigint preview_revision
    }
    preview["ingest.preview_row · S"] {
        uuid id PK
        uuid batch_id FK
        integer row_no
        bigint revision
        uuid receipt_id FK
    }
    receipt["ingest.receipt · S"] {
        uuid id PK
        uuid batch_id FK
        bigint preview_revision
        bytea selection_hash
        uuid job_id FK
    }
    observation["evidence.observation · S"] {
        uuid id PK
        uuid source_id FK
        uuid prior_id FK
        timestamptz available_at
    }
    schedule["runtime.schedule · S"] {
        uuid id PK
        uuid grant_id FK
        timestamptz due_at
    }
    job["runtime.job · S"] {
        uuid id PK
        uuid schedule_id FK
        uuid principal_id FK
        uuid grant_id FK
        text occurrence_key
        bigint lease_token
    }
    attempt["runtime.attempt · S"] {
        uuid id PK
        uuid job_id FK
        bigint lease_token
    }
    mutation["runtime.mutation_key · S"] {
        uuid id PK
        text operation
        text client_key
        bytea request_digest
        uuid receipt_ref
    }
    outbox["runtime.outbox · S"] {
        uuid id PK
        text event_key
        text consumer
        text purpose
    }
    delivery["runtime.delivery · S"] {
        uuid id PK
        uuid outbox_id FK
        integer attempt_no
        uuid attempt_key UK
        text state
    }
    audit["runtime.audit_event · S"] {
        uuid id PK
        uuid correlation_id
        uuid actor_ref
        text outcome
    }
    account["identity.account · cross-view"]
    grant["policy.grant · cross-view"]
    source ||..o{ artifact : supplies
    source ||..o{ batch : identifiesSource
    artifact |o..o{ batch : optionalInput
    account ||..o{ batch : importActor
    batch ||..o{ preview : previews
    batch ||..o{ receipt : confirmsRevision
    receipt |o..o{ preview : consumesRows
    job |o..o{ receipt : optionalFollowUp
    source ||..o{ observation : provenance
    observation |o..o{ observation : priorRevision
    grant ||..o{ schedule : authorisesSchedule
    schedule |o..o{ job : occurrence
    account |o..o{ job : principal
    grant |o..o{ job : serviceAuthority
    job ||..o{ attempt : fenceAttempts
    outbox ||..o{ delivery : deliveryAttempts
```

Use the dictionary’s composite uniqueness for previews, receipts, jobs, attempts and outbox intents. The delivery link is a physical FK. An outbox intent written by a job has transactional coupling to its result. Its Phase 1 schema has no job FK. `mutation_key.receipt_ref` is a typed service lookup. `audit_event.actor_ref` and target tokens are opaque, with the common scoped workspace relationship.

## Phase 1 class diagram

Logical domain objects and service/repository boundaries. Names are roles for implementation review. They do not prescribe classes for each table. API handlers call use-case services. Database access stays behind scoped repositories and restricted routines. Evaluate generating a fuller class diagram from real code once the interfaces exist. Apply [D-042](DECISIONS.md) to the candidate generator and compare its output with actual module dependencies before adopting it.

```mermaid
classDiagram
    direction LR
    namespace Identity {
        class SessionManager {
            verifyFactor()
            authenticate()
        }
        class Session {
            expiresAt
            generation
        }
        class ScopeBinder {
            bindSession()
            bindLease()
        }
    }
    namespace Ingest {
        class ImportService {
            preview()
            confirm()
        }
        class ImportBatch {
            previewRevision
        }
        class ImportReceipt {
            selectionHash
        }
        class ImportRepository {
            lockBatch()
            findReceipt()
        }
    }
    namespace Runtime {
        class JobRunner {
            claim()
            publish()
        }
        class Job {
            occurrenceKey
            leaseToken
        }
        class JobRepository {
            claimMetadata()
            publishFenced()
        }
        class DeliveryService {
            dispatch()
            reconcile()
        }
        class OutboxIntent {
            eventKey
            purpose
        }
        class DeliveryAttempt {
            attemptKey
            state
        }
        class OutboxRepository {
            recordAttempt()
            recordOutcome()
        }
    }
    namespace Recovery {
        class RecoveryService {
            restoreInQuarantine()
        }
        class BackupManifest {
            objectDigests
            journalCheckpoint
        }
    }
    SessionManager --> Session : verifies
    SessionManager ..> ScopeBinder : supplies session proof
    ImportService ..> ScopeBinder : scopes request
    ImportService --> ImportRepository : persists
    ImportRepository --> ImportBatch : locks
    ImportBatch "1" --> "0..*" ImportReceipt : confirmed revisions
    ImportService ..> Job : queues in same transaction
    JobRunner ..> ScopeBinder : supplies lease proof
    JobRunner --> JobRepository : claims and fences
    JobRepository --> Job : persists transition
    JobRepository ..> OutboxIntent : writes atomically
    DeliveryService --> OutboxRepository : records outcomes
    OutboxRepository --> OutboxIntent : locks intent
    OutboxIntent "1" --> "0..*" DeliveryAttempt : attempts
    RecoveryService --> BackupManifest : verifies
    RecoveryService ..> OutboxRepository : reconciles in quarantine
```

## Platform use cases

The diagram shows actor-to-capability associations. Follow the IDs into the [shared requirements](../product/PRD.md#shared-requirements) and [domain requirements](../product/PRD.md#domain-requirements). The capability map includes later phases. The [implementation plan](../planning/IMPLEMENTATION_PLAN.md) establishes when each capability is available.

```mermaid
flowchart LR
    owner["Owner"]
    scheduler["Local scheduler"]
    provider["Eligible provider"]
    visitor["Public visitor"]
    subgraph private[Private platform]
        access(["Sign in, manage grants and stop actions · CORE-01, CORE-04"])
        evidence(["Import and confirm evidence · CORE-02"])
        recovery(["Export, delete and restore · NFR-02"])
        monitoring(["Run jobs and review alerts · CORE-05"])
        investments(["Monitor holdings and review evidence, decisions and outcomes · INV-01–03, CORE-03"])
        ipo(["Assess IPOs and record owner applications · IPO-01"])
        expenses(["Reconcile spending and review investable cash · EXP-01"])
        movies(["Manage collection, choose and rate titles · MOV-01, CORE-06"])
        cinema(["Compare shows, venues and cost · CIN-01"])
        music(["Discover recordings and approve playlist additions · MUS-01"])
        shopping(["Compare products and save findings · SHP-01"])
        technology(["Review relevant updates · TEC-01"])
        career(["Review openings, track and approve submissions · CAR-01"])
        exchange(["Supply permitted evidence or carry an authorised effect · CORE-02, CORE-04, CORE-05"])
    end
    subgraph public[Isolated public site]
        portfolio(["Approve or read public portfolio and use contact flow · WEB-01"])
    end
    owner --- access
    owner --- evidence
    owner --- recovery
    owner --- monitoring
    owner --- investments
    owner --- ipo
    owner --- expenses
    owner --- movies
    owner --- cinema
    owner --- music
    owner --- shopping
    owner --- technology
    owner --- career
    owner --- portfolio
    scheduler --- monitoring
    provider --- exchange
    visitor --- portfolio
```

The scheduler uses restricted due-schedule and claim routines. Provider adapters have purpose-specific permissions. The owner executes trades and IPO applications independently. Public visitors and the public site have no private-session or database path. [Module ownership](SYSTEM_DESIGN.md#module-responsibilities-and-contracts) · [Provider approval](../technical/PROVIDERS.md)
