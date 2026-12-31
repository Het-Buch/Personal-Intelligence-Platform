"""Refuse to lower the generation that ends a person's old jobs, as for the other generations.

There is no downgrade because a lower number would let work of before a recovery run again.
"""

from alembic import op


revision = "0017_personal_goes_forward"
down_revision = "0016_ended_authority"


def upgrade() -> None:
    # The trigger control_generation_forward already calls this for every change of a control row.
    op.execute("""
        CREATE OR REPLACE FUNCTION policy.reject_generation_decrease() RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, pg_temp
        AS $$
        BEGIN
            IF NEW.kill_generation < OLD.kill_generation
               OR NEW.privacy_generation < OLD.privacy_generation
               OR NEW.authority_generation < OLD.authority_generation
               OR NEW.personal_generation < OLD.personal_generation THEN
                RAISE EXCEPTION 'A control generation cannot go down' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
