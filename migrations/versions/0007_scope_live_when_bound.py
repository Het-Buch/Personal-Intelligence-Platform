"""Refuse a scope that expired while its insert waited for a foreign key.

There is no downgrade because it would delete audit records.
"""

from alembic import op


revision = "0007_scope_live_when_bound"
down_revision = "0006_owner_scope"


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION identity.require_live_scope() RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, pg_temp
        AS $$
        BEGIN
            IF NEW.expires_at <= clock_timestamp() THEN
                RAISE EXCEPTION 'The scope was refused' USING ERRCODE = '28000';
            END IF;
            RETURN NULL;
        END;
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION identity.require_live_scope() FROM PUBLIC")
    # PostgreSQL runs these triggers in name order, and its foreign key triggers start with "RI_".
    # A WHEN condition would be read before the foreign keys wait, so the function reads the clock.
    op.execute("""
        CREATE TRIGGER transaction_scope_live AFTER INSERT ON identity.transaction_scope
        FOR EACH ROW EXECUTE FUNCTION identity.require_live_scope()
    """)
