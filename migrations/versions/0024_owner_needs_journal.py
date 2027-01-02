"""Refuse the first owner until the journal of deletions has begun.

Setup is closed after that, so a database with an owner and without a journal could never start one.
"""

from alembic import op


revision = "0024_owner_needs_journal"
down_revision = "0023_journal_start"

DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
FRESH = """
    IF current_setting('transaction_isolation') <> 'read committed' THEN
        RAISE EXCEPTION 'Use a read committed transaction' USING ERRCODE = '25001';
    END IF;"""
LOCK = "PERFORM pg_advisory_xact_lock(hashtextextended('identity.create_first_owner', 0));"


def upgrade() -> None:
    op.execute("GRANT CREATE ON SCHEMA identity TO pip_identity")
    op.execute("SET LOCAL ROLE pip_identity")
    # The same routine as before, with one more condition under the same lock. A refusal keeps the approval.
    op.execute(f"""
        CREATE OR REPLACE FUNCTION identity.create_first_owner(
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
            IF NOT EXISTS (SELECT j.id FROM privacy.journal AS j) THEN
                RAISE EXCEPTION 'The journal of deletions has not begun' USING ERRCODE = '55000';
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
    op.execute("SET LOCAL ROLE pip_schema_owner")
    op.execute("REVOKE CREATE ON SCHEMA identity FROM pip_identity")
