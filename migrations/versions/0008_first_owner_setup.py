"""Add the failure limits and the routine that creates the first owner once.

There is no downgrade because it would delete accounts and reset the limits.
"""

from alembic import op


revision = "0008_first_owner_setup"
down_revision = "0007_scope_live_when_bound"

DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
# Later statements must see the current rows, so an older snapshot is refused.
FRESH = """
    IF current_setting('transaction_isolation') <> 'read committed' THEN
        RAISE EXCEPTION 'Use a read committed transaction' USING ERRCODE = '25001';
    END IF;"""


def upgrade() -> None:
    # The keys are HMACs, because a plain hash of a mail address can be guessed.
    op.execute("""
        CREATE TABLE identity.auth_failure (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            login_key bytea NOT NULL CHECK (octet_length(login_key) = 32),
            source_key bytea NOT NULL CHECK (octet_length(source_key) = 32)
        )
    """)
    for name in ("login_key", "source_key"):
        op.execute(f"CREATE INDEX auth_failure_{name}_idx ON identity.auth_failure ({name})")
    op.execute("CREATE INDEX auth_failure_time_idx ON identity.auth_failure (created_at)")
    op.execute("ALTER TABLE identity.auth_failure ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY")

    op.execute("GRANT USAGE ON SCHEMA identity, policy, runtime TO pip_identity")
    op.execute("GRANT USAGE ON SCHEMA identity TO pip_setup")
    op.execute("GRANT SELECT, INSERT, DELETE ON identity.auth_failure TO pip_identity")
    op.execute("CREATE POLICY identity_all ON identity.auth_failure TO pip_identity USING (true)")
    op.execute("GRANT SELECT (id) ON identity.account TO pip_identity")
    op.execute("CREATE POLICY identity_read ON identity.account FOR SELECT TO pip_identity USING (true)")
    for table, columns in (
        ("identity.account", "id, login, password_hash, state"),
        ("identity.workspace", "id, owner_id, name, state, finance_home"),
        ("identity.membership", "id, owner_id, workspace_id, principal_id, role, state"),
        ("identity.owner_setting", "id, owner_id, workspace_id"),
        ("identity.factor", "id, account_id, kind, secret_ref, last_step, recovery_hash"),
        ("policy.control", "id, owner_id, workspace_id"),
        ("runtime.audit_event", "id, owner_id, workspace_id, actor_kind, actor_ref, correlation_id, use_case, outcome"),
    ):
        op.execute(f"GRANT INSERT ({columns}) ON {table} TO pip_identity")
        op.execute(f"CREATE POLICY identity_add ON {table} FOR INSERT TO pip_identity WITH CHECK (true)")

    op.execute("GRANT CREATE ON SCHEMA identity TO pip_identity")
    op.execute("SET LOCAL ROLE pip_identity")
    # The caller commits this before it checks a proof, so a crash or a parallel guess still counts.
    # ponytail: one lock for every attempt. Lock each key when many people sign in at once.
    op.execute(f"""
        CREATE FUNCTION identity.reserve_attempt(login bytea, source bytea) RETURNS uuid
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            reserved uuid;
        BEGIN
            {FRESH}
            PERFORM pg_advisory_xact_lock(hashtextextended('identity.auth_failure', 0));
            DELETE FROM identity.auth_failure WHERE created_at <= clock_timestamp() - interval '15 minutes';
            IF (SELECT count(*) FROM identity.auth_failure WHERE login_key = login) < 5
               AND (SELECT count(*) FROM identity.auth_failure WHERE source_key = source) < 5 THEN
                INSERT INTO identity.auth_failure (login_key, source_key) VALUES (login, source)
                RETURNING id INTO reserved;
            END IF;
            RETURN reserved;
        END;
        $$
    """)
    op.execute(f"""
        CREATE FUNCTION identity.clear_attempt(reserved uuid) RETURNS void
        LANGUAGE sql {DEFINER}
        AS $$ DELETE FROM identity.auth_failure WHERE id = reserved $$
    """)
    # Any account closes setup for good, a disabled one too.
    op.execute(f"""
        CREATE FUNCTION identity.setup_is_open() RETURNS boolean
        LANGUAGE sql STABLE {DEFINER}
        AS $$ SELECT NOT EXISTS (SELECT FROM identity.account) $$
    """)
    op.execute(f"""
        CREATE FUNCTION identity.create_first_owner(
            login text, password_hash text, secret_ref uuid, proved_step bigint, recovery_hashes text[]
        ) RETURNS void
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            owner uuid := gen_random_uuid();
            home uuid := gen_random_uuid();
            current_step bigint;
        BEGIN
            {FRESH}
            PERFORM pg_advisory_xact_lock(hashtextextended('identity.create_first_owner', 0));
            IF NOT identity.setup_is_open() THEN
                RAISE EXCEPTION 'Setup is closed' USING ERRCODE = '55000';
            END IF;
            IF (SELECT count(DISTINCT code) FROM unnest(recovery_hashes) AS code) <> 10
               OR cardinality(recovery_hashes) <> 10 THEN
                RAISE EXCEPTION 'Ten recovery codes are needed' USING ERRCODE = '23514';
            END IF;
            INSERT INTO identity.account (id, login, password_hash, state)
            VALUES (owner, create_first_owner.login, create_first_owner.password_hash, 'active');
            INSERT INTO identity.workspace (id, owner_id, name, state, finance_home)
            VALUES (home, owner, 'Home', 'active', true);
            INSERT INTO identity.membership (id, owner_id, workspace_id, principal_id, role, state)
            VALUES (gen_random_uuid(), owner, home, owner, 'owner', 'active');
            INSERT INTO identity.owner_setting (id, owner_id, workspace_id) VALUES (gen_random_uuid(), owner, home);
            INSERT INTO policy.control (id, owner_id, workspace_id) VALUES (gen_random_uuid(), owner, home);
            INSERT INTO identity.factor (id, account_id, kind, secret_ref, last_step)
            VALUES (gen_random_uuid(), owner, 'totp', create_first_owner.secret_ref, proved_step);
            INSERT INTO identity.factor (id, account_id, kind, recovery_hash)
            SELECT gen_random_uuid(), owner, 'recovery_code', code FROM unnest(recovery_hashes) AS code;
            INSERT INTO runtime.audit_event
                (id, owner_id, workspace_id, actor_kind, actor_ref, correlation_id, use_case, outcome)
            VALUES (gen_random_uuid(), owner, home, 'operator', NULL, gen_random_uuid(), 'identity.first_owner', 'allowed');
            -- This comes last, so no wait above can carry an old code past its time.
            current_step := floor(extract(epoch FROM clock_timestamp()) / 30);
            IF proved_step NOT IN (current_step, current_step - 1) THEN
                RAISE EXCEPTION 'The authenticator code has expired' USING ERRCODE = '28000';
            END IF;
        END;
        $$
    """)
    routines = ("identity.reserve_attempt(bytea, bytea)", "identity.clear_attempt(uuid)", "identity.setup_is_open()",
                "identity.create_first_owner(text, text, uuid, bigint, text[])")
    op.execute(f"REVOKE ALL ON FUNCTION {', '.join(routines)} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {', '.join(routines)} TO pip_setup")
    op.execute("SET LOCAL ROLE pip_schema_owner")
    op.execute("REVOKE CREATE ON SCHEMA identity FROM pip_identity")
