"""Apply Phase 1 migrations only after the local database startup checks."""

import sys

from alembic import context

from app.database import MIGRATION_ROLE, SCHEMA_OWNER, DatabasePolicyError, create_database_engine, driver_summary


if context.is_offline_mode():
    raise RuntimeError("Phase 1 migrations require a checked live PostgreSQL connection.")

engine = create_database_engine(MIGRATION_ROLE)
try:
    with engine.connect() as connection:
        print(f"Synthetic migration database checked. {driver_summary()}.", file=sys.stderr)
        connection.exec_driver_sql(f"SET ROLE {SCHEMA_OWNER}")
        stale = connection.exec_driver_sql(
            "SELECT count(*) FROM pg_catalog.pg_tables WHERE tableowner <> current_user "
            "AND schemaname <> 'information_schema' AND schemaname !~ '^pg_'"
        ).scalar_one()
        if stale:
            raise DatabasePolicyError(
                "This database has tables from an earlier layout. Recreate the synthetic database."
            )
        connection.commit()  # Keeps the role and leaves the migration its own transaction.
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()
finally:
    engine.dispose()
