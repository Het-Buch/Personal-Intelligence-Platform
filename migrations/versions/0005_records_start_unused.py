"""Refuse a sign-in record that is already used, consumed or revoked when it is created.

There is no downgrade because it would delete sign-in records and owner settings.
"""

from alembic import op


revision = "0005_records_start_unused"
down_revision = "0004_clock_at_issue_and_use"


def upgrade() -> None:
    for table, ended in (
        ("membership", "NEW.revoked_at IS NOT NULL"),
        ("factor", "NEW.used_at IS NOT NULL OR NEW.revoked_at IS NOT NULL"),
        ("challenge", "NEW.consumed_at IS NOT NULL OR NEW.tries <> 0"),
        ("session", "NEW.revoked_at IS NOT NULL"),
    ):
        op.execute(f"""
            CREATE TRIGGER {table}_unused BEFORE INSERT ON identity.{table}
            FOR EACH ROW WHEN ({ended}) EXECUTE FUNCTION identity.reject_change()
        """)
