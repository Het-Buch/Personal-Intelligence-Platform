"""Use up the setup approval in the same transaction that creates the first owner.

There is no downgrade because it would delete accounts and reset the limits.
"""

from alembic import op


revision = "0009_setup_approval"
down_revision = "0008_first_owner_setup"

DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
# Later statements must see the current rows, so an older snapshot is refused.
FRESH = """
    IF current_setting('transaction_isolation') <> 'read committed' THEN
        RAISE EXCEPTION 'Use a read committed transaction' USING ERRCODE = '25001';
    END IF;"""
LOCK = "PERFORM pg_advisory_xact_lock(hashtextextended('identity.create_first_owner', 0));"


def upgrade() -> None:
    # An approval lasts 15 minutes from its creation. There is never more than one.
    op.execute("""
        CREATE TABLE identity.setup_approval (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            proof_hash bytea NOT NULL CHECK (octet_length(proof_hash) = 32)
        )
    """)
    op.execute("CREATE UNIQUE INDEX setup_approval_one_uq ON identity.setup_approval ((true))")
    op.execute("ALTER TABLE identity.setup_approval ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY")
    op.execute("GRANT SELECT, INSERT (proof_hash), DELETE ON identity.setup_approval TO pip_identity")
    op.execute("CREATE POLICY identity_all ON identity.setup_approval TO pip_identity USING (true)")
    op.execute("GRANT SELECT (secret_ref) ON identity.factor TO pip_identity")
    op.execute("CREATE POLICY identity_read ON identity.factor FOR SELECT TO pip_identity USING (true)")

    op.execute("GRANT CREATE ON SCHEMA identity TO pip_identity")
    op.execute("SET LOCAL ROLE pip_identity")
    # The earlier form has no approval and no QR deadline, so it must not stay beside the new one.
    op.execute("DROP FUNCTION identity.create_first_owner(text, text, uuid, bigint, text[])")
    op.execute(f"""
        CREATE FUNCTION identity.open_setup(proof bytea) RETURNS boolean
        LANGUAGE plpgsql {DEFINER}
        AS $$
        BEGIN
            {FRESH}
            {LOCK}
            IF NOT identity.setup_is_open() THEN
                RETURN false;
            END IF;
            DELETE FROM identity.setup_approval;
            INSERT INTO identity.setup_approval (proof_hash) VALUES (sha256(proof));
            RETURN true;
        END;
        $$
    """)
    op.execute(f"""
        CREATE FUNCTION identity.setup_is_approved(proof bytea) RETURNS boolean
        LANGUAGE sql {DEFINER}
        AS $$
            SELECT EXISTS (
                SELECT FROM identity.setup_approval
                WHERE proof_hash = sha256(proof) AND created_at + interval '15 minutes' > clock_timestamp()
            )
        $$
    """)
    # The lock makes this wait for a setup that is still being committed.
    op.execute(f"""
        CREATE FUNCTION identity.secret_is_linked(reference uuid) RETURNS boolean
        LANGUAGE plpgsql {DEFINER}
        AS $$
        BEGIN
            {FRESH}
            {LOCK}
            RETURN EXISTS (SELECT FROM identity.factor WHERE secret_ref = reference);
        END;
        $$
    """)
    op.execute(f"""
        CREATE FUNCTION identity.create_first_owner(
            proof bytea, login text, password_hash text, secret_ref uuid, proved_step bigint,
            recovery_hashes text[], qr_deadline timestamptz
        ) RETURNS void
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            owner uuid := gen_random_uuid();
            home uuid := gen_random_uuid();
            approved_until timestamptz;
            checked_at timestamptz;
            current_step bigint;
        BEGIN
            {FRESH}
            {LOCK}
            IF NOT identity.setup_is_open() THEN
                RAISE EXCEPTION 'Setup is closed' USING ERRCODE = '55000';
            END IF;
            DELETE FROM identity.setup_approval WHERE proof_hash = sha256(proof)
            RETURNING created_at + interval '15 minutes' INTO approved_until;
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
            -- These come last and share one time, so no wait above can carry an old proof past its deadline.
            -- A missing value is refused too. Any refusal also puts the approval back.
            checked_at := clock_timestamp();
            current_step := floor(extract(epoch FROM checked_at) / 30);
            IF (approved_until > checked_at) IS NOT TRUE THEN
                RAISE EXCEPTION 'The setup secret was used, replaced or has expired' USING ERRCODE = '28000';
            END IF;
            IF (qr_deadline > checked_at AND qr_deadline <= checked_at + interval '5 minutes') IS NOT TRUE THEN
                RAISE EXCEPTION 'The QR has expired' USING ERRCODE = '28000';
            END IF;
            IF (proved_step IN (current_step, current_step - 1)) IS NOT TRUE THEN
                RAISE EXCEPTION 'The authenticator code has expired' USING ERRCODE = '28000';
            END IF;
        END;
        $$
    """)
    routines = ("identity.open_setup(bytea)", "identity.setup_is_approved(bytea)", "identity.secret_is_linked(uuid)",
                "identity.create_first_owner(bytea, text, text, uuid, bigint, text[], timestamptz)")
    op.execute(f"REVOKE ALL ON FUNCTION {', '.join(routines)} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {', '.join(routines)} TO pip_setup")
    op.execute("SET LOCAL ROLE pip_schema_owner")
    op.execute("REVOKE CREATE ON SCHEMA identity FROM pip_identity")
