"""Create the job and audit tables and bind each transaction to one owner.

A session token or a job lease proof opens the scope. The caller never names an owner.
There is no downgrade because it would delete audit records.
"""

from alembic import op


revision = "0006_owner_scope"
down_revision = "0005_records_start_unused"

SCOPED = """
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    owner_id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    UNIQUE (owner_id, workspace_id, id),
    FOREIGN KEY (owner_id, workspace_id) REFERENCES identity.workspace (owner_id, id)"""
CODE = "text COLLATE \"C\" CHECK ({0} ~ '^[a-z][a-z0-9_.]{{0,63}}$')"
SHORT = "text NOT NULL CHECK (btrim({0}) <> '' AND length({0}) <= 200)"


def create_tables() -> None:
    op.execute("CREATE SCHEMA runtime")
    op.execute(f"""
        CREATE TABLE runtime.schedule ({SCOPED},
            kind {CODE.format("kind")} NOT NULL,
            period_rule {SHORT.format("period_rule")},
            time_zone {SHORT.format("time_zone")},
            grant_id uuid NOT NULL,
            enabled boolean NOT NULL DEFAULT false,
            due_at timestamptz NOT NULL CHECK (isfinite(due_at)),
            revision bigint NOT NULL DEFAULT 1 CHECK (revision > 0),
            UNIQUE (owner_id, workspace_id, kind, grant_id, period_rule),
            FOREIGN KEY (owner_id, workspace_id, grant_id) REFERENCES policy."grant" (owner_id, workspace_id, id)
        )
    """)
    op.execute("CREATE INDEX schedule_grant_idx ON runtime.schedule (owner_id, workspace_id, grant_id)")
    op.execute("CREATE INDEX schedule_due_idx ON runtime.schedule (due_at, id) WHERE enabled")

    # Only a running job holds a lease. The worker keeps the random proof and the table its SHA-256.
    op.execute(f"""
        CREATE TABLE runtime.job ({SCOPED},
            kind {CODE.format("kind")} NOT NULL,
            occurrence_key {SHORT.format("occurrence_key")},
            period_key {SHORT.format("period_key")},
            refresh_generation bigint NOT NULL DEFAULT 1 CHECK (refresh_generation > 0),
            schedule_id uuid,
            principal_id uuid,
            grant_id uuid,
            authority_generation bigint NOT NULL CHECK (authority_generation > 0),
            privacy_generation bigint NOT NULL CHECK (privacy_generation > 0),
            input_revision bigint NOT NULL CHECK (input_revision > 0),
            input jsonb NOT NULL CHECK (jsonb_typeof(input) = 'object' AND octet_length(input::text) <= 65536),
            result jsonb CHECK (jsonb_typeof(result) = 'object' AND octet_length(result::text) <= 65536),
            state text NOT NULL DEFAULT 'queued' CHECK (state IN
                ('queued', 'running', 'retry_wait', 'done', 'failed', 'superseded', 'cancelled')),
            priority smallint NOT NULL DEFAULT 0,
            due_at timestamptz NOT NULL CHECK (isfinite(due_at)),
            attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
            lease_token bigint NOT NULL DEFAULT 0 CHECK (lease_token >= 0),
            lease_expires_at timestamptz CHECK (isfinite(lease_expires_at)),
            lease_proof_hash bytea CHECK (octet_length(lease_proof_hash) = 32),
            UNIQUE (owner_id, workspace_id, kind, occurrence_key),
            FOREIGN KEY (owner_id, workspace_id, schedule_id) REFERENCES runtime.schedule (owner_id, workspace_id, id),
            FOREIGN KEY (owner_id, workspace_id, principal_id)
                REFERENCES identity.membership (owner_id, workspace_id, principal_id),
            FOREIGN KEY (owner_id, workspace_id, grant_id) REFERENCES policy."grant" (owner_id, workspace_id, id),
            CHECK (num_nonnulls(principal_id, grant_id) = 1),
            CHECK (schedule_id IS NULL OR grant_id IS NOT NULL),
            CHECK (result IS NULL OR state = 'done'),
            CHECK ((state = 'running') = (lease_expires_at IS NOT NULL)),
            CHECK ((state = 'running') = (lease_proof_hash IS NOT NULL))
        )
    """)
    for column in ("schedule_id", "principal_id", "grant_id"):
        op.execute(f"""
            CREATE INDEX job_{column}_idx ON runtime.job (owner_id, workspace_id, {column})
            WHERE {column} IS NOT NULL
        """)
    op.execute("CREATE INDEX job_period_idx ON runtime.job (owner_id, workspace_id, kind, period_key)")
    op.execute("""
        CREATE INDEX job_due_idx ON runtime.job (due_at, priority DESC, id)
        WHERE state IN ('queued', 'retry_wait')
    """)
    op.execute("CREATE INDEX job_lease_idx ON runtime.job (lease_expires_at, id) WHERE state = 'running'")
    op.execute("""
        CREATE TRIGGER job_unused BEFORE INSERT ON runtime.job
        FOR EACH ROW WHEN (NEW.state <> 'queued' OR NEW.attempts <> 0 OR NEW.lease_token <> 0)
        EXECUTE FUNCTION identity.reject_change()
    """)
    fixed = ("id, created_at, owner_id, workspace_id, kind, occurrence_key, period_key, refresh_generation, "
             "schedule_id, principal_id, grant_id, authority_generation, privacy_generation, input_revision, input")
    before, after = (", ".join(f"{row}.{name}" for name in fixed.split(", ")) for row in ("OLD", "NEW"))
    # A finished job never changes. A new lease needs a higher token and a new proof. A renewal keeps both.
    op.execute(f"""
        CREATE TRIGGER job_fixed BEFORE UPDATE ON runtime.job
        FOR EACH ROW WHEN (
            ({before}) IS DISTINCT FROM ({after})
            OR NEW.lease_token < OLD.lease_token OR NEW.attempts < OLD.attempts
            OR OLD.state IN ('done', 'failed', 'superseded', 'cancelled')
            OR (OLD.state IN ('queued', 'retry_wait') AND NEW.state NOT IN (OLD.state, 'running', 'cancelled'))
            OR (OLD.state = 'running' AND NEW.state = 'queued')
            OR (NEW.state = 'running' AND (NEW.lease_token = OLD.lease_token)
                <> (NEW.lease_proof_hash IS NOT DISTINCT FROM OLD.lease_proof_hash))
        )
        EXECUTE FUNCTION identity.reject_change()
    """)

    op.execute("ALTER TABLE identity.session ADD UNIQUE (id, account_id)")
    # Keys prove that the person belongs to this workspace and that the session is theirs.
    # Only the binder proves that the session was issued for this workspace.
    op.execute(f"""
        CREATE TABLE identity.transaction_scope ({SCOPED},
            backend_pid integer NOT NULL,
            transaction_id xid8 NOT NULL,
            principal_id uuid,
            session_id uuid,
            job_id uuid,
            lease_token bigint CHECK (lease_token > 0),
            purpose {CODE.format("purpose")} NOT NULL,
            authority_generation bigint NOT NULL CHECK (authority_generation > 0),
            expires_at timestamptz NOT NULL CHECK (isfinite(expires_at)),
            UNIQUE (backend_pid, transaction_id),
            FOREIGN KEY (owner_id, workspace_id, principal_id)
                REFERENCES identity.membership (owner_id, workspace_id, principal_id),
            FOREIGN KEY (session_id, principal_id) REFERENCES identity.session (id, account_id),
            FOREIGN KEY (owner_id, workspace_id, job_id) REFERENCES runtime.job (owner_id, workspace_id, id),
            CHECK (num_nonnulls(session_id, job_id) = 1),
            CHECK (session_id IS NULL OR principal_id IS NOT NULL),
            CHECK ((job_id IS NULL) = (lease_token IS NULL))
        )
    """)
    op.execute("CREATE INDEX transaction_scope_expiry_idx ON identity.transaction_scope (expires_at)")
    for name, columns in (
        ("session", "session_id, principal_id"),
        ("principal", "owner_id, workspace_id, principal_id"),
        ("job", "owner_id, workspace_id, job_id"),
    ):
        op.execute(f"CREATE INDEX transaction_scope_{name}_idx ON identity.transaction_scope ({columns})")


# The person behind a session, or the live lease of a job, for this transaction only.
CURRENT = """
    FROM identity.transaction_scope
    WHERE backend_pid = pg_backend_pid() AND transaction_id = pg_current_xact_id_if_assigned()
      AND expires_at > clock_timestamp()"""
DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, pg_temp"


def create_readers() -> None:
    # PostgreSQL would repeat a malformed value in its own cast error.
    for name in ("owner", "workspace"):
        op.execute(f"""
            CREATE FUNCTION identity.scope_{name}() RETURNS uuid
            LANGUAGE plpgsql STABLE {DEFINER}
            AS $$
            DECLARE
                selected text := NULLIF(current_setting('app.{name}_id', true), '');
            BEGIN
                IF NOT pg_input_is_valid(selected, 'uuid') THEN
                    RAISE EXCEPTION 'The scope is not valid' USING ERRCODE = '22023';
                END IF;
                RETURN (SELECT {name}_id {CURRENT} AND {name}_id = selected::uuid);
            END;
            $$
        """)
    for name in ("principal", "job"):
        op.execute(f"""
            CREATE FUNCTION identity.scope_{name}() RETURNS uuid
            LANGUAGE sql STABLE {DEFINER}
            AS $$ SELECT {name}_id {CURRENT} $$
        """)


# Later statements must see the current rows, so an older snapshot is refused.
REFUSE = "RAISE EXCEPTION 'The scope was refused' USING ERRCODE = '28000'"
FRESH = f"""
    IF current_setting('transaction_isolation') <> 'read committed' THEN
        {REFUSE};
    END IF;"""
SELECTORS = """
    PERFORM set_config('app.owner_id', found_row.owner_id::text, true),
            set_config('app.workspace_id', found_row.workspace_id::text, true);"""


def create_binders() -> None:
    # Locks follow the documented order. Only fixed columns are read before them.
    op.execute(f"""
        CREATE FUNCTION identity.bind_session(proof bytea) RETURNS void
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            found_row record;
            allowed boolean;
            current_generation bigint;
            seen timestamptz;
            deadline timestamptz;
        BEGIN
            {FRESH}
            SELECT s.id, s.account_id, s.membership_id, s.generation, s.expires_at, m.owner_id, m.workspace_id
            INTO found_row
            FROM identity.session AS s
            JOIN identity.membership AS m ON m.id = s.membership_id
            JOIN identity.workspace AS w ON w.id = m.workspace_id AND w.state = 'active'
            WHERE s.token_hash = sha256(proof);

            PERFORM FROM identity.account
            WHERE id = found_row.account_id AND state = 'active' AND credential_generation = found_row.generation
            FOR SHARE;
            allowed := FOUND;
            SELECT authority_generation INTO current_generation FROM policy.control
            WHERE owner_id = found_row.owner_id AND workspace_id = found_row.workspace_id
            FOR SHARE;
            allowed := allowed AND FOUND;
            PERFORM FROM identity.membership
            WHERE id = found_row.membership_id AND state = 'active'
            FOR SHARE;
            allowed := allowed AND FOUND;
            SELECT seen_at INTO seen FROM identity.session
            WHERE id = found_row.id AND revoked_at IS NULL
            FOR SHARE;
            allowed := allowed AND FOUND;

            deadline := LEAST(found_row.expires_at, seen + interval '30 minutes');
            IF NOT allowed OR deadline <= clock_timestamp() THEN
                {REFUSE};
            END IF;
            INSERT INTO identity.transaction_scope (id, owner_id, workspace_id, backend_pid, transaction_id,
                principal_id, session_id, purpose, authority_generation, expires_at)
            VALUES (gen_random_uuid(), found_row.owner_id, found_row.workspace_id, pg_backend_pid(),
                pg_current_xact_id(), found_row.account_id, found_row.id, 'session', current_generation, deadline);
            {SELECTORS}
        END;
        $$
    """)
    # A service grant names the runner, the job kind and a target. Unknown targets are refused.
    op.execute(f"""
        CREATE FUNCTION identity.bind_job(job uuid, proof bytea) RETURNS void
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            found_row record;
            allowed boolean := true;
            granted_from timestamptz := '-infinity';
            granted_until timestamptz;
            token bigint;
            deadline timestamptz;
            checked_at timestamptz;
        BEGIN
            {FRESH}
            SELECT j.id, j.owner_id, j.workspace_id, j.kind, j.principal_id, j.grant_id,
                   j.authority_generation, j.privacy_generation
            INTO found_row
            FROM runtime.job AS j
            JOIN identity.workspace AS w ON w.id = j.workspace_id AND w.state = 'active'
            WHERE j.id = job AND j.lease_proof_hash = sha256(proof);

            IF found_row.principal_id IS NOT NULL THEN
                PERFORM FROM identity.account
                WHERE id = found_row.principal_id AND state = 'active'
                FOR SHARE;
                allowed := FOUND;
            END IF;
            PERFORM FROM policy.control
            WHERE owner_id = found_row.owner_id AND workspace_id = found_row.workspace_id AND NOT stopped
              AND authority_generation = found_row.authority_generation
              AND privacy_generation = found_row.privacy_generation
            FOR SHARE;
            allowed := allowed AND FOUND;
            IF found_row.principal_id IS NOT NULL THEN
                PERFORM FROM identity.membership
                WHERE owner_id = found_row.owner_id AND workspace_id = found_row.workspace_id
                  AND principal_id = found_row.principal_id AND state = 'active'
                FOR SHARE;
            ELSE
                SELECT valid_from, expires_at INTO granted_from, granted_until FROM policy."grant"
                WHERE owner_id = found_row.owner_id AND workspace_id = found_row.workspace_id
                  AND id = found_row.grant_id AND service_key = 'job_runner' AND purpose = found_row.kind
                  AND CASE target_kind WHEN 'identity.workspace' THEN target_ref = found_row.workspace_id
                      ELSE false END
                  AND revoked_at IS NULL
                FOR SHARE;
            END IF;
            allowed := allowed AND FOUND;
            -- The worker updates this row later. Two shared locks on it would block each other.
            SELECT lease_token, lease_expires_at INTO token, deadline FROM runtime.job
            WHERE id = found_row.id AND state = 'running' AND lease_proof_hash = sha256(proof)
            FOR NO KEY UPDATE;
            allowed := allowed AND FOUND;

            checked_at := clock_timestamp();
            deadline := LEAST(deadline, granted_until);
            IF NOT allowed OR granted_from > checked_at OR deadline <= checked_at THEN
                {REFUSE};
            END IF;
            INSERT INTO identity.transaction_scope (id, owner_id, workspace_id, backend_pid, transaction_id,
                principal_id, job_id, lease_token, purpose, authority_generation, expires_at)
            VALUES (gen_random_uuid(), found_row.owner_id, found_row.workspace_id, pg_backend_pid(),
                pg_current_xact_id(), found_row.principal_id, found_row.id, token, found_row.kind,
                found_row.authority_generation, deadline);
            {SELECTORS}
        END;
        $$
    """)


# What the binder may read. It may lock the rows marked true and change none of them.
BINDER_READS = (
    ("identity.workspace", "id, state", False),
    ("identity.account", "id, state, credential_generation", True),
    ("identity.membership", "id, owner_id, workspace_id, principal_id, state", True),
    ("identity.session", "id, account_id, membership_id, token_hash, generation, seen_at, expires_at, revoked_at", True),
    ("policy.control", "id, owner_id, workspace_id, stopped, privacy_generation, authority_generation", True),
    ('policy."grant"', "id, owner_id, workspace_id, service_key, purpose, target_kind, target_ref, "
                       "valid_from, expires_at, revoked_at", True),
    ("runtime.job", "id, owner_id, workspace_id, kind, principal_id, grant_id, authority_generation, "
                    "privacy_generation, state, lease_token, lease_expires_at, lease_proof_hash", True),
)
IN_SCOPE = "owner_id = (SELECT identity.scope_owner()) AND workspace_id = (SELECT identity.scope_workspace())"


def upgrade() -> None:
    create_tables()

    op.execute("GRANT USAGE ON SCHEMA identity, policy, runtime TO pip_scope_binder")
    op.execute("GRANT USAGE ON SCHEMA identity, runtime TO pip_api, pip_worker")
    for table, columns, locks in BINDER_READS:
        op.execute(f"GRANT SELECT ({columns}) ON {table} TO pip_scope_binder")
        op.execute(f"CREATE POLICY binder_read ON {table} FOR SELECT TO pip_scope_binder USING (true)")
        if locks:
            # PostgreSQL asks for UPDATE before it locks a row. The check refuses every real change.
            op.execute(f"GRANT UPDATE (id) ON {table} TO pip_scope_binder")
            op.execute(f"""
                CREATE POLICY binder_lock ON {table} FOR UPDATE TO pip_scope_binder
                USING (true) WITH CHECK (false)
            """)
    op.execute("GRANT SELECT, INSERT ON identity.transaction_scope TO pip_scope_binder")
    own = "backend_pid = pg_backend_pid() AND transaction_id = pg_current_xact_id_if_assigned()"
    op.execute(f"""
        CREATE POLICY binder_read ON identity.transaction_scope FOR SELECT TO pip_scope_binder USING ({own})
    """)
    op.execute(f"""
        CREATE POLICY binder_add ON identity.transaction_scope FOR INSERT TO pip_scope_binder WITH CHECK ({own})
    """)

    # The binder owns its routines, so row security applies to them as it does to the binder.
    op.execute("GRANT CREATE ON SCHEMA identity TO pip_scope_binder")
    op.execute("SET LOCAL ROLE pip_scope_binder")
    create_readers()
    create_binders()
    readers = "identity.scope_owner(), identity.scope_workspace(), identity.scope_principal(), identity.scope_job()"
    binders = "identity.bind_session(bytea), identity.bind_job(uuid, bytea)"
    op.execute(f"REVOKE ALL ON FUNCTION {readers}, {binders} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {readers} TO pip_api, pip_worker")
    op.execute("GRANT EXECUTE ON FUNCTION identity.bind_session(bytea) TO pip_api")
    op.execute("GRANT EXECUTE ON FUNCTION identity.bind_job(uuid, bytea) TO pip_worker")
    op.execute("SET LOCAL ROLE pip_schema_owner")
    op.execute("REVOKE CREATE ON SCHEMA identity FROM pip_scope_binder")

    # The database fills in owner, workspace, actor and time. The logins cannot supply them.
    op.execute(f"""
        CREATE TABLE runtime.audit_event ({SCOPED},
            actor_kind text NOT NULL CHECK (actor_kind IN ('account', 'service', 'operator'))
                DEFAULT CASE WHEN identity.scope_job() IS NULL THEN 'account' ELSE 'service' END,
            actor_ref uuid DEFAULT COALESCE(identity.scope_job(), identity.scope_principal()),
            correlation_id uuid NOT NULL,
            occurred_at timestamptz NOT NULL DEFAULT clock_timestamp() CHECK (isfinite(occurred_at)),
            use_case {CODE.format("use_case")} NOT NULL,
            target_token uuid,
            outcome text NOT NULL CHECK (outcome IN ('allowed', 'denied', 'failed')),
            reason_code {CODE.format("reason_code")},
            CHECK (actor_kind = 'operator' OR actor_ref IS NOT NULL)
        )
    """)
    op.execute("""
        ALTER TABLE runtime.audit_event
            ALTER owner_id SET DEFAULT identity.scope_owner(),
            ALTER workspace_id SET DEFAULT identity.scope_workspace()
    """)
    op.execute("""
        CREATE INDEX audit_event_correlation_idx
        ON runtime.audit_event (owner_id, workspace_id, correlation_id, occurred_at)
    """)
    op.execute("CREATE INDEX audit_event_time_idx ON runtime.audit_event (owner_id, workspace_id, occurred_at, id)")
    for table in ("runtime.schedule", "runtime.job", "runtime.audit_event", "identity.transaction_scope"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY")

    op.execute(f"""
        CREATE POLICY scope_read ON identity.owner_setting FOR SELECT TO pip_api, pip_worker USING ({IN_SCOPE})
    """)
    op.execute("GRANT SELECT ON identity.owner_setting TO pip_api, pip_worker")
    op.execute(f"CREATE POLICY scope_read ON runtime.job FOR SELECT TO pip_api USING ({IN_SCOPE})")
    op.execute("GRANT SELECT (id, created_at, kind, period_key, state, due_at, attempts) ON runtime.job TO pip_api")
    op.execute(f"""
        CREATE POLICY scope_add ON runtime.audit_event FOR INSERT TO pip_api, pip_worker WITH CHECK ({IN_SCOPE})
    """)
    op.execute("""
        GRANT INSERT (id, correlation_id, use_case, target_token, outcome, reason_code)
        ON runtime.audit_event TO pip_api, pip_worker
    """)
