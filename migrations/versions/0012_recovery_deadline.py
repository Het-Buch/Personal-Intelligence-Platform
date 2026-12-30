"""Return the stored end of a recovery, so that the program shows and checks the same moment as the database.

There is no downgrade because it would delete sign-in records.
"""

from alembic import op


revision = "0012_recovery_deadline"
down_revision = "0011_recovery_and_disable"

OPEN_RECOVERY = "identity.open_recovery(uuid, bigint, uuid, bytea)"


def upgrade() -> None:
    op.execute("GRANT CREATE ON SCHEMA identity TO pip_identity")
    op.execute("SET LOCAL ROLE pip_identity")
    # PostgreSQL cannot change what a function returns, so the earlier form is removed first.
    op.execute(f"DROP FUNCTION {OPEN_RECOVERY}")
    op.execute("""
        CREATE FUNCTION identity.open_recovery(
            person uuid, verified_generation bigint, counted_try uuid, challenge_token bytea
        ) RETURNS timestamptz
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$
        DECLARE
            deadline timestamptz := clock_timestamp() + interval '5 minutes';
            allowed boolean;
        BEGIN
            -- Later statements must see the current rows, so an older snapshot is refused.
            IF current_setting('transaction_isolation') <> 'read committed' THEN
                RAISE EXCEPTION 'Use a read committed transaction' USING ERRCODE = '25001';
            END IF;
            PERFORM FROM identity.account
            WHERE id = person AND state = 'active' AND credential_generation = verified_generation
            FOR NO KEY UPDATE;
            allowed := FOUND;
            DELETE FROM identity.auth_failure WHERE id = counted_try;
            IF NOT allowed OR NOT FOUND THEN
                RAISE EXCEPTION 'Recovery was refused' USING ERRCODE = '28000';
            END IF;
            DELETE FROM identity.challenge WHERE account_id = person AND purpose = 'enrol';
            INSERT INTO identity.challenge (id, account_id, token_hash, pre_session_hash, purpose, expires_at)
            VALUES (gen_random_uuid(), person, sha256(challenge_token), sha256(challenge_token), 'enrol', deadline);
            RETURN deadline;
        END;
        $$
    """)
    op.execute(f"REVOKE ALL ON FUNCTION {OPEN_RECOVERY} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {OPEN_RECOVERY} TO pip_setup")
    op.execute("SET LOCAL ROLE pip_schema_owner")
    op.execute("REVOKE CREATE ON SCHEMA identity FROM pip_identity")
