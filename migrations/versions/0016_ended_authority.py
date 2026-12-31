"""End a person's waiting work when their account is recovered or disabled, and keep job inputs from the scheduler.

There is no downgrade because it would let work of before a recovery run again.
"""

from alembic import op


revision = "0016_ended_authority"
down_revision = "0015_stops_and_refresh"

DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
IN_SCOPE = "owner_id = (SELECT identity.scope_owner()) AND workspace_id = (SELECT identity.scope_workspace())"
WAITING = "state IN ('queued', 'retry_wait')"


def own(role: str, schema: str, *statements: str) -> None:
    """Create routines that belong to a role, so that row security applies to them as it does to the role."""
    op.execute(f"GRANT CREATE ON SCHEMA {schema} TO {role}")
    op.execute(f"SET LOCAL ROLE {role}")
    for statement in statements:
        op.execute(statement)
    op.execute("SET LOCAL ROLE pip_schema_owner")
    op.execute(f"REVOKE CREATE ON SCHEMA {schema} FROM {role}")


def upgrade() -> None:
    # A person's job of an earlier authority generation than this one is never made again.
    # ponytail: one number for each workspace. Move it to the membership when a workspace has a second member,
    # because the recovery of one person now also ends the waiting jobs of the others.
    op.execute("""
        ALTER TABLE policy.control ADD personal_generation bigint NOT NULL DEFAULT 1,
        ADD CHECK (personal_generation BETWEEN 1 AND authority_generation)
    """)
    op.execute("GRANT UPDATE (personal_generation) ON policy.control TO pip_identity")
    op.execute("GRANT SELECT (personal_generation) ON policy.control TO pip_scope_binder")
    # The binder already checks and locks the one job to make again. It hands over the input of that job only.
    op.execute("GRANT SELECT (input) ON runtime.job TO pip_scope_binder")
    op.execute("DROP POLICY refresh_add ON runtime.job")
    op.execute("REVOKE SELECT (input) ON runtime.job FROM pip_schedule_dispatcher")
    op.execute("""
        CREATE POLICY refresh_add ON runtime.job FOR INSERT TO pip_schedule_dispatcher
        WITH CHECK (state = 'queued' AND attempts = 0 AND EXISTS (
            SELECT FROM runtime.job AS old
            WHERE old.owner_id = job.owner_id AND old.workspace_id = job.workspace_id AND old.kind = job.kind
              AND old.state = 'cancelled' AND old.refresh_generation = job.refresh_generation - 1
              AND old.period_key = job.period_key
              AND old.principal_id IS NOT DISTINCT FROM job.principal_id
              AND old.grant_id IS NOT DISTINCT FROM job.grant_id
              AND old.privacy_generation = job.privacy_generation
        ))
    """)
    own(
        "pip_identity", "identity",
        f"""
        CREATE OR REPLACE FUNCTION identity.end_authority(person uuid, actor text, done text, stop boolean) RETURNS void
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            place record;
            request uuid := gen_random_uuid();
        BEGIN
            FOR place IN
                SELECT owner_id, workspace_id FROM identity.membership WHERE principal_id = person
                ORDER BY owner_id, workspace_id
            LOOP
                UPDATE policy.control
                SET authority_generation = authority_generation + 1, personal_generation = authority_generation + 1,
                    kill_generation = kill_generation + stop::integer, stopped = stopped OR stop, revision = revision + 1
                WHERE owner_id = place.owner_id AND workspace_id = place.workspace_id;
                INSERT INTO runtime.audit_event
                    (id, owner_id, workspace_id, actor_kind, actor_ref, correlation_id, use_case, outcome)
                VALUES (gen_random_uuid(), place.owner_id, place.workspace_id, actor,
                    CASE actor WHEN 'account' THEN person END, request, done, 'allowed');
            END LOOP;
            UPDATE identity.session SET revoked_at = clock_timestamp()
            WHERE account_id = person AND revoked_at IS NULL;
            DELETE FROM identity.challenge WHERE account_id = person;
        END;
        $$
        """,
    )
    # PostgreSQL cannot change what a function returns, so the earlier form is removed first.
    own(
        "pip_scope_binder", "identity",
        "DROP FUNCTION identity.lock_passed_job()",
        f"""
        CREATE FUNCTION identity.lock_passed_job(
            OUT job_id uuid, OUT remake boolean, OUT current_authority bigint, OUT job_input jsonb
        )
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            found_row record;
            same_privacy boolean;
            still_personal boolean;
        BEGIN
            SELECT j.id, j.owner_id, j.workspace_id, j.kind, j.principal_id, j.grant_id, j.authority_generation,
                   j.privacy_generation
            INTO found_row FROM runtime.job AS j
            JOIN identity.workspace AS w ON w.id = j.workspace_id AND w.state = 'active'
            JOIN policy.control AS c ON c.owner_id = j.owner_id AND c.workspace_id = j.workspace_id AND NOT c.stopped
            WHERE j.{WAITING}
              AND (j.authority_generation < c.authority_generation OR j.privacy_generation < c.privacy_generation)
            ORDER BY j.id LIMIT 1;
            IF NOT FOUND THEN
                RETURN;
            END IF;

            IF found_row.principal_id IS NOT NULL THEN
                PERFORM FROM identity.account WHERE id = found_row.principal_id AND state = 'active' FOR SHARE;
                remake := FOUND;
            ELSE
                remake := true;
            END IF;
            SELECT c.authority_generation, c.privacy_generation = found_row.privacy_generation,
                   found_row.authority_generation >= c.personal_generation
            INTO current_authority, same_privacy, still_personal FROM policy.control AS c
            WHERE c.owner_id = found_row.owner_id AND c.workspace_id = found_row.workspace_id AND NOT c.stopped
            FOR SHARE;
            IF NOT FOUND THEN
                RETURN;
            END IF;
            IF found_row.principal_id IS NOT NULL THEN
                PERFORM FROM identity.membership AS m
                WHERE m.owner_id = found_row.owner_id AND m.workspace_id = found_row.workspace_id
                  AND m.principal_id = found_row.principal_id AND m.state = 'active'
                FOR SHARE;
                remake := remake AND still_personal;
            ELSE
                PERFORM FROM policy."grant" AS g
                WHERE g.owner_id = found_row.owner_id AND g.workspace_id = found_row.workspace_id
                  AND g.id = found_row.grant_id
                FOR SHARE;
                -- The clock is read after the wait for the lock.
                PERFORM FROM policy."grant" AS g
                WHERE g.owner_id = found_row.owner_id AND g.workspace_id = found_row.workspace_id
                  AND g.id = found_row.grant_id AND g.revoked_at IS NULL AND g.service_key = 'job_runner'
                  AND g.purpose = found_row.kind AND g.target_kind = 'identity.workspace'
                  AND g.target_ref = g.workspace_id AND g.valid_from <= clock_timestamp()
                  AND COALESCE(g.expires_at > clock_timestamp(), true);
            END IF;
            remake := remake AND FOUND AND same_privacy;
            -- The job comes last. The caller gets its input only when it has to be made again.
            SELECT j.id, CASE WHEN remake THEN j.input END INTO job_id, job_input FROM runtime.job AS j
            WHERE j.id = found_row.id AND j.{WAITING}
            FOR UPDATE SKIP LOCKED;
        END;
        $$
        """,
        "REVOKE ALL ON FUNCTION identity.lock_passed_job() FROM PUBLIC",
        "GRANT EXECUTE ON FUNCTION identity.lock_passed_job() TO pip_schedule_dispatcher",
    )
    own(
        "pip_schedule_dispatcher", "runtime",
        rf"""
        CREATE OR REPLACE FUNCTION runtime.refresh_job() RETURNS boolean
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            passed record;
            earlier record;
        BEGIN
            SELECT * INTO passed FROM identity.lock_passed_job();
            SELECT j.id, j.owner_id, j.workspace_id, j.kind, j.occurrence_key, j.period_key, j.refresh_generation,
                   j.schedule_id, j.principal_id, j.grant_id, j.privacy_generation, j.input_revision, j.priority,
                   j.due_at
            INTO earlier FROM runtime.job AS j
            WHERE j.id = passed.job_id;
            IF NOT FOUND THEN
                RETURN false;
            END IF;
            UPDATE runtime.job AS j SET state = 'cancelled' WHERE j.id = earlier.id;
            IF passed.remake THEN
                -- Every key ends in the refresh generation.
                INSERT INTO runtime.job (id, owner_id, workspace_id, kind, occurrence_key, period_key,
                    refresh_generation, schedule_id, principal_id, grant_id, authority_generation, privacy_generation,
                    input_revision, input, priority, due_at)
                VALUES (gen_random_uuid(), earlier.owner_id, earlier.workspace_id, earlier.kind,
                    regexp_replace(earlier.occurrence_key, '/[0-9]+$', '') || '/' || earlier.refresh_generation + 1,
                    earlier.period_key, earlier.refresh_generation + 1, earlier.schedule_id,
                    earlier.principal_id, earlier.grant_id, passed.current_authority, earlier.privacy_generation,
                    earlier.input_revision, passed.job_input, earlier.priority, earlier.due_at);
            END IF;
            RETURN true;
        END;
        $$
        """,
    )
    # A malformed ID finds no receipt, so that the job fails with its own reason and not as a database error.
    op.execute("DROP POLICY lease_read ON ingest.receipt")
    op.execute(f"""
        CREATE POLICY lease_read ON ingest.receipt FOR SELECT TO pip_worker
        USING ({IN_SCOPE} AND id = (
            SELECT CASE WHEN pg_input_is_valid(j.input ->> 'receipt_id', 'uuid')
                        THEN (j.input ->> 'receipt_id')::uuid END
            FROM runtime.job AS j
        ))
    """)
