"""Fix sign-in deadlines and session membership at issue, and limit an IPO to one lot.

Foreign keys carry the rules between tables, because forced row security does not hide rows
from them. A trigger that updated another table would silently change nothing.
There is no downgrade because it would delete sign-in records and owner settings.
"""

from alembic import op


revision = "0003_session_and_deadline_rules"
down_revision = "0002_sign_in_and_permissions"


def upgrade() -> None:
    op.execute("""
        ALTER TABLE identity.owner_setting
            DROP CONSTRAINT owner_setting_ipo_lot_cap_check,
            ADD CONSTRAINT owner_setting_ipo_lot_cap_check CHECK (ipo_lot_cap = 1)
    """)

    # A live session needs a live membership. Issue and revocation lock the same membership row.
    op.execute("""
        ALTER TABLE identity.membership
            ADD COLUMN live_id uuid GENERATED ALWAYS AS (CASE WHEN state = 'active' THEN id END) STORED UNIQUE,
            ADD CHECK (isfinite(revoked_at))
    """)
    op.execute("""
        ALTER TABLE identity.session
            ADD COLUMN live_membership_id uuid
                GENERATED ALWAYS AS (CASE WHEN revoked_at IS NULL THEN membership_id END) STORED
                REFERENCES identity.membership (live_id),
            ADD COLUMN prior_id uuid UNIQUE CHECK (prior_id <> id),
            ADD UNIQUE (id, account_id, membership_id, expires_at),
            -- A rotated session keeps the account, membership and absolute expiry of the one before.
            ADD FOREIGN KEY (prior_id, account_id, membership_id, expires_at)
                REFERENCES identity.session (id, account_id, membership_id, expires_at),
            ADD CHECK (isfinite(password_verified_at) AND password_verified_at <= created_at),
            ADD CHECK (isfinite(code_verified_at) AND code_verified_at <= created_at),
            ADD CHECK (prior_id IS NOT NULL OR (
                created_at - password_verified_at <= interval '5 minutes'
                AND created_at - code_verified_at <= interval '5 minutes'
            )),
            ADD CHECK (seen_at <= expires_at),
            ADD CHECK (isfinite(revoked_at))
    """)
    op.execute("CREATE INDEX session_live_membership_idx ON identity.session (live_membership_id)")
    op.execute("""
        ALTER TABLE identity.challenge
            ADD CHECK (consumed_at >= created_at AND consumed_at <= expires_at)
    """)
    op.execute("""
        ALTER TABLE identity.factor
            ADD CHECK (isfinite(used_at)),
            ADD CHECK (isfinite(revoked_at))
    """)

    op.execute("""
        CREATE FUNCTION identity.stamp_issue() RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, pg_temp
        AS $$
        BEGIN
            NEW.created_at := now();
            IF TG_TABLE_NAME = 'session' THEN
                NEW.seen_at := now();
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    for table in ("challenge", "session"):
        op.execute(f"""
            CREATE TRIGGER {table}_issue BEFORE INSERT ON identity.{table}
            FOR EACH ROW EXECUTE FUNCTION identity.stamp_issue()
        """)

    op.execute("""
        CREATE FUNCTION identity.reject_change() RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, pg_temp
        AS $$
        BEGIN
            RAISE EXCEPTION 'This change to % is not allowed', TG_TABLE_NAME USING ERRCODE = '23514';
        END;
        $$
    """)

    def set_once(column):
        return f"(OLD.{column} IS NOT NULL AND NEW.{column} IS DISTINCT FROM OLD.{column})"

    for table, fixed, one_way in (
        ("membership", "id, created_at, owner_id, workspace_id, principal_id", "false"),
        ("factor", "id, created_at, account_id, kind, secret_ref, recovery_hash",
         f"NEW.last_step < OLD.last_step OR {set_once('used_at')} OR {set_once('revoked_at')}"),
        # A challenge is consumed at the database time, so an expired one cannot be backdated.
        ("challenge", "id, created_at, account_id, token_hash, pre_session_hash, purpose, expires_at",
         f"NEW.tries < OLD.tries OR {set_once('consumed_at')} "
         "OR (OLD.consumed_at IS NULL AND NEW.consumed_at <> now())"),
        # Another request may have started later, so the last-seen limit is the clock, not now().
        ("session", "id, created_at, account_id, membership_id, token_hash, auth_level, generation, "
                    "password_verified_at, code_verified_at, expires_at, prior_id",
         f"NEW.seen_at < OLD.seen_at OR NEW.seen_at > clock_timestamp() OR {set_once('revoked_at')}"),
    ):
        before, after = (", ".join(f"{row}.{name}" for name in fixed.split(", ")) for row in ("OLD", "NEW"))
        op.execute(f"""
            CREATE TRIGGER {table}_fixed BEFORE UPDATE ON identity.{table}
            FOR EACH ROW WHEN (({before}) IS DISTINCT FROM ({after}) OR {one_way})
            EXECUTE FUNCTION identity.reject_change()
        """)
    op.execute("REVOKE ALL ON FUNCTION identity.stamp_issue(), identity.reject_change() FROM PUBLIC, pip_api")
