"""Apply Phase 1 migrations only after the local database startup checks."""

import sys

from alembic import context

from app.database import create_database_engine, driver_summary


if context.is_offline_mode():
    raise RuntimeError("Phase 1 migrations require a checked live PostgreSQL connection.")

engine = create_database_engine(migration=True)
try:
    with engine.connect() as connection:
        print(f"Synthetic migration database checked. {driver_summary()}.", file=sys.stderr)
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()
finally:
    engine.dispose()
