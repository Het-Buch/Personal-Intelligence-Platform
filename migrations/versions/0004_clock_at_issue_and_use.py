"""Take sign-in times from the clock instead of the start of the transaction.

now() stays at the start of the transaction, so a slow one could use an expired record.
There is no downgrade because it would delete sign-in records and owner settings.
"""

from alembic import op


revision = "0004_clock_at_issue_and_use"
down_revision = "0003_session_and_deadline_rules"


def upgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION identity.stamp_issue() RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, pg_temp
        AS $$
        BEGIN
            NEW.created_at := clock_timestamp();
            IF TG_TABLE_NAME = 'session' THEN
                NEW.seen_at := NEW.created_at;
            END IF;
            RETURN NEW;
        END;
        $$
    """)

    # PostgreSQL locks the row before this trigger runs, so the time is taken after any wait.
    # The existing check compares the same time with the deadline.
    op.execute("""
        CREATE FUNCTION identity.stamp_consumed() RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, pg_temp
        AS $$
        BEGIN
            NEW.consumed_at := clock_timestamp();
            RETURN NEW;
        END;
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION identity.stamp_consumed() FROM PUBLIC, pip_api")
    op.execute("""
        CREATE TRIGGER challenge_consumed BEFORE UPDATE ON identity.challenge
        FOR EACH ROW WHEN (OLD.consumed_at IS NULL AND NEW.consumed_at IS NOT NULL)
        EXECUTE FUNCTION identity.stamp_consumed()
    """)
    op.execute("""
        CREATE OR REPLACE TRIGGER challenge_fixed BEFORE UPDATE ON identity.challenge
        FOR EACH ROW WHEN (
            (OLD.id, OLD.created_at, OLD.account_id, OLD.token_hash, OLD.pre_session_hash, OLD.purpose, OLD.expires_at)
            IS DISTINCT FROM
            (NEW.id, NEW.created_at, NEW.account_id, NEW.token_hash, NEW.pre_session_hash, NEW.purpose, NEW.expires_at)
            OR NEW.tries < OLD.tries
            OR (OLD.consumed_at IS NOT NULL AND NEW.consumed_at IS DISTINCT FROM OLD.consumed_at)
        )
        EXECUTE FUNCTION identity.reject_change()
    """)
