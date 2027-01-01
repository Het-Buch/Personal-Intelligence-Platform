"""Let the login for backups read every table. It changes nothing and no program of the app uses it."""

from alembic import op


revision = "0022_backup_login"
down_revision = "0021_source_deletion"


def upgrade() -> None:
    # A later migration that adds a table must name this login too. Until then no backup can be made.
    for schema in ("evidence", "identity", "ingest", "policy", "privacy", "public", "runtime"):
        op.execute(f"GRANT USAGE ON SCHEMA {schema} TO pip_backup")
        op.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO pip_backup")
