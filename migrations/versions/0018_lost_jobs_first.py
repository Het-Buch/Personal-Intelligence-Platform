"""Let a lost job keep its due time, so that it runs before the jobs that became due after it.

There is no downgrade because a long queue could then hold a lost job up without a limit.
"""

from alembic import op


revision = "0018_lost_jobs_first"
down_revision = "0017_personal_goes_forward"

DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
MAX_ATTEMPTS = 3


def own(role: str, schema: str, *statements: str) -> None:
    """Create routines that belong to a role, so that row security applies to them as it does to the role."""
    op.execute(f"GRANT CREATE ON SCHEMA {schema} TO {role}")
    op.execute(f"SET LOCAL ROLE {role}")
    for statement in statements:
        op.execute(statement)
    op.execute("SET LOCAL ROLE pip_schema_owner")
    op.execute(f"REVOKE CREATE ON SCHEMA {schema} FROM {role}")


def upgrade() -> None:
    op.execute("REVOKE UPDATE (due_at) ON runtime.job FROM pip_schedule_dispatcher")
    own(
        "pip_schedule_dispatcher", "runtime",
        f"""
        CREATE OR REPLACE FUNCTION runtime.recover_jobs() RETURNS integer
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            lost record;
            recovered integer := 0;
        BEGIN
            FOR lost IN
                SELECT j.id, j.owner_id, j.workspace_id, j.lease_token, j.attempts FROM runtime.job AS j
                WHERE j.state = 'running' AND j.lease_expires_at <= statement_timestamp()
                ORDER BY j.lease_expires_at, j.id
                FOR UPDATE SKIP LOCKED
            LOOP
                -- There is no attempt when the worker stopped between the claim and its first write.
                UPDATE runtime.attempt AS a
                SET finished_at = clock_timestamp(), outcome = 'lost', reason_code = 'lease_expired'
                WHERE a.owner_id = lost.owner_id AND a.workspace_id = lost.workspace_id AND a.job_id = lost.id
                  AND a.lease_token = lost.lease_token AND a.finished_at IS NULL;
                UPDATE runtime.job AS j
                SET state = CASE WHEN lost.attempts < {MAX_ATTEMPTS} THEN 'retry_wait' ELSE 'failed' END,
                    lease_expires_at = NULL, lease_proof_hash = NULL
                WHERE j.id = lost.id;
                recovered := recovered + 1;
            END LOOP;
            RETURN recovered;
        END;
        $$
        """,
    )
