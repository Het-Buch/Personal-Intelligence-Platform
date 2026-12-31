"""Claim, run and recover jobs. A worker proves its lease before every read and write.

There is no downgrade because it would delete the record of what ran.
"""

from alembic import op


revision = "0014_job_runner"
down_revision = "0013_file_import"

DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
IN_SCOPE = "owner_id = (SELECT identity.scope_owner()) AND workspace_id = (SELECT identity.scope_workspace())"
THIS_JOB = f"{IN_SCOPE} AND {{0}} = (SELECT identity.scope_job())"
MAX_ATTEMPTS = 3
LEASE = "interval '60 seconds'"


def own(role: str, schema: str, *statements: str) -> None:
    """Create routines that belong to a role, so that row security applies to them as it does to the role."""
    op.execute(f"GRANT CREATE ON SCHEMA {schema} TO {role}")
    op.execute(f"SET LOCAL ROLE {role}")
    for statement in statements:
        op.execute(statement)
    op.execute("SET LOCAL ROLE pip_schema_owner")
    op.execute(f"REVOKE CREATE ON SCHEMA {schema} FROM {role}")


def upgrade() -> None:
    op.execute(f"""
        CREATE TABLE runtime.attempt (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            created_at timestamptz NOT NULL DEFAULT now(),
            owner_id uuid NOT NULL DEFAULT identity.scope_owner(),
            workspace_id uuid NOT NULL DEFAULT identity.scope_workspace(),
            job_id uuid NOT NULL,
            lease_token bigint NOT NULL CHECK (lease_token > 0),
            started_at timestamptz NOT NULL DEFAULT clock_timestamp() CHECK (isfinite(started_at)),
            finished_at timestamptz CHECK (isfinite(finished_at)),
            outcome text CHECK (outcome IN ('done', 'retry', 'failed', 'superseded', 'lost')),
            reason_code text COLLATE "C" CHECK (reason_code ~ '^[a-z][a-z0-9_.]{{0,63}}$'),
            UNIQUE (owner_id, workspace_id, id),
            UNIQUE (owner_id, workspace_id, job_id, lease_token),
            FOREIGN KEY (owner_id, workspace_id, job_id) REFERENCES runtime.job (owner_id, workspace_id, id),
            CHECK ((finished_at IS NULL) = (outcome IS NULL)),
            CHECK (outcome IS NOT NULL OR reason_code IS NULL)
        )
    """)
    op.execute("CREATE INDEX attempt_started_idx ON runtime.attempt (owner_id, workspace_id, started_at)")
    op.execute("""
        CREATE TRIGGER fixed BEFORE UPDATE ON runtime.attempt
        FOR EACH ROW WHEN (
            (OLD.id, OLD.created_at, OLD.owner_id, OLD.workspace_id, OLD.job_id, OLD.lease_token, OLD.started_at)
            IS DISTINCT FROM
            (NEW.id, NEW.created_at, NEW.owner_id, NEW.workspace_id, NEW.job_id, NEW.lease_token, NEW.started_at)
            OR OLD.finished_at IS NOT NULL
        )
        EXECUTE FUNCTION identity.reject_change()
    """)
    op.execute("ALTER TABLE runtime.attempt ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY")

    create_checks()
    create_claim()
    create_recovery()
    create_dispatch()
    grant_worker()


def create_checks() -> None:
    """The binder already reads authority. It answers yes or no, so that no other role has to read it."""
    op.execute("GRANT SELECT (id, owner_id, workspace_id, kind, grant_id) ON runtime.schedule TO pip_scope_binder")
    op.execute("CREATE POLICY binder_read ON runtime.schedule FOR SELECT TO pip_scope_binder USING (true)")
    old = "expires_at < clock_timestamp() - interval '1 hour'"
    op.execute("GRANT DELETE ON identity.transaction_scope TO pip_scope_binder")
    for name, action in (("binder_read_old", "SELECT"), ("binder_clear", "DELETE")):
        op.execute(f"""
            CREATE POLICY {name} ON identity.transaction_scope FOR {action} TO pip_scope_binder USING ({old})
        """)
    live_grant = """
        g.revoked_at IS NULL AND g.service_key = 'job_runner' AND g.target_kind = 'identity.workspace'
        AND g.target_ref = g.workspace_id AND g.valid_from <= clock_timestamp()
        AND COALESCE(g.expires_at > clock_timestamp(), true)"""
    own(
        "pip_scope_binder", "identity",
        # The claim holds the job by then, so this only reads. A lock here would reverse the lock order of the bind.
        f"""
        CREATE FUNCTION identity.job_may_run(job uuid) RETURNS boolean
        LANGUAGE sql STABLE {DEFINER}
        AS $$
            SELECT EXISTS (
                SELECT FROM runtime.job AS j
                JOIN identity.workspace AS w ON w.id = j.workspace_id AND w.state = 'active'
                JOIN policy.control AS c ON c.owner_id = j.owner_id AND c.workspace_id = j.workspace_id
                    AND NOT c.stopped AND c.authority_generation = j.authority_generation
                    AND c.privacy_generation = j.privacy_generation
                WHERE j.id = job AND CASE WHEN j.principal_id IS NULL THEN EXISTS (
                    SELECT FROM policy."grant" AS g
                    WHERE g.owner_id = j.owner_id AND g.workspace_id = j.workspace_id AND g.id = j.grant_id
                      AND g.purpose = j.kind AND {live_grant}
                ) ELSE EXISTS (
                    SELECT FROM identity.membership AS m
                    JOIN identity.account AS a ON a.id = m.principal_id AND a.state = 'active'
                    WHERE m.owner_id = j.owner_id AND m.workspace_id = j.workspace_id
                      AND m.principal_id = j.principal_id AND m.state = 'active'
                ) END
            )
        $$
        """,
        # Locks control, then the grant. The caller locks the schedule after them.
        f"""
        CREATE FUNCTION identity.lock_schedule_authority(
            schedule uuid, OUT authority_generation bigint, OUT privacy_generation bigint
        )
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            found_row record;
        BEGIN
            SELECT s.owner_id, s.workspace_id, s.kind, s.grant_id INTO found_row
            FROM runtime.schedule AS s
            JOIN identity.workspace AS w ON w.id = s.workspace_id AND w.state = 'active'
            WHERE s.id = schedule;
            SELECT c.authority_generation, c.privacy_generation INTO authority_generation, privacy_generation
            FROM policy.control AS c
            WHERE c.owner_id = found_row.owner_id AND c.workspace_id = found_row.workspace_id AND NOT c.stopped
            FOR SHARE;
            IF NOT FOUND THEN
                RETURN;
            END IF;
            PERFORM FROM policy."grant" AS g
            WHERE g.owner_id = found_row.owner_id AND g.workspace_id = found_row.workspace_id
              AND g.id = found_row.grant_id
            FOR SHARE;
            -- The clock is read after the wait for the lock.
            PERFORM FROM policy."grant" AS g
            WHERE g.owner_id = found_row.owner_id AND g.workspace_id = found_row.workspace_id
              AND g.id = found_row.grant_id AND g.purpose = found_row.kind AND {live_grant};
            IF NOT FOUND THEN
                authority_generation := NULL;
                privacy_generation := NULL;
            END IF;
        END;
        $$
        """,
        f"""
        CREATE FUNCTION identity.clear_old_scopes() RETURNS void
        LANGUAGE sql {DEFINER}
        AS $$ DELETE FROM identity.transaction_scope WHERE {old} $$
        """,
        "REVOKE ALL ON FUNCTION identity.job_may_run(uuid), identity.lock_schedule_authority(uuid), "
        "identity.clear_old_scopes() FROM PUBLIC",
        "GRANT EXECUTE ON FUNCTION identity.job_may_run(uuid) TO pip_job_claimer",
        "GRANT EXECUTE ON FUNCTION identity.lock_schedule_authority(uuid) TO pip_schedule_dispatcher",
        "GRANT EXECUTE ON FUNCTION identity.clear_old_scopes() TO pip_worker",
    )


def create_claim() -> None:
    op.execute("GRANT USAGE ON SCHEMA identity, runtime TO pip_job_claimer, pip_schedule_dispatcher")
    op.execute("""
        GRANT SELECT (id, kind, state, due_at, priority, attempts, lease_token),
              UPDATE (state, attempts, lease_token, lease_expires_at, lease_proof_hash)
        ON runtime.job TO pip_job_claimer
    """)
    op.execute("""
        CREATE POLICY claim_read ON runtime.job FOR SELECT TO pip_job_claimer
        USING (state IN ('queued', 'retry_wait', 'running'))
    """)
    op.execute("""
        CREATE POLICY claim_change ON runtime.job FOR UPDATE TO pip_job_claimer
        USING (state IN ('queued', 'retry_wait')) WITH CHECK (state = 'running')
    """)
    own(
        "pip_job_claimer", "runtime",
        f"""
        CREATE FUNCTION runtime.claim_job(new_proof_hash bytea)
        RETURNS TABLE (job_id uuid, job_kind text, token bigint)
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            chosen uuid;
        BEGIN
            SELECT j.id INTO chosen FROM runtime.job AS j
            WHERE j.state IN ('queued', 'retry_wait') AND j.due_at <= statement_timestamp()
              AND j.attempts < {MAX_ATTEMPTS} AND identity.job_may_run(j.id)
            ORDER BY j.due_at, j.priority DESC, j.id
            LIMIT 1
            FOR UPDATE SKIP LOCKED;
            RETURN QUERY
                UPDATE runtime.job AS j
                SET state = 'running', attempts = j.attempts + 1, lease_token = j.lease_token + 1,
                    lease_proof_hash = new_proof_hash, lease_expires_at = clock_timestamp() + {LEASE}
                WHERE j.id = chosen
                RETURNING j.id, j.kind, j.lease_token;
        END;
        $$
        """,
        "REVOKE ALL ON FUNCTION runtime.claim_job(bytea) FROM PUBLIC",
        "GRANT EXECUTE ON FUNCTION runtime.claim_job(bytea) TO pip_worker",
    )


def create_recovery() -> None:
    """An expired lease goes back to waiting, or to failed after the last attempt. Only then can it be claimed."""
    op.execute("""
        GRANT SELECT (id, owner_id, workspace_id, kind, occurrence_key, state, attempts, lease_token, lease_expires_at),
              UPDATE (state, due_at, lease_expires_at, lease_proof_hash)
        ON runtime.job TO pip_schedule_dispatcher
    """)
    op.execute("""
        GRANT SELECT (owner_id, workspace_id, job_id, lease_token, finished_at),
              UPDATE (finished_at, outcome, reason_code)
        ON runtime.attempt TO pip_schedule_dispatcher
    """)
    op.execute("CREATE POLICY dispatch_read ON runtime.job FOR SELECT TO pip_schedule_dispatcher USING (true)")
    op.execute("""
        CREATE POLICY recover_change ON runtime.job FOR UPDATE TO pip_schedule_dispatcher
        USING (state = 'running' AND lease_expires_at <= clock_timestamp())
        WITH CHECK (state IN ('retry_wait', 'failed'))
    """)
    op.execute("CREATE POLICY dispatch_read ON runtime.attempt FOR SELECT TO pip_schedule_dispatcher USING (true)")
    op.execute("""
        CREATE POLICY recover_change ON runtime.attempt FOR UPDATE TO pip_schedule_dispatcher
        USING (finished_at IS NULL) WITH CHECK (outcome = 'lost')
    """)
    own(
        "pip_schedule_dispatcher", "runtime",
        f"""
        CREATE FUNCTION runtime.recover_jobs() RETURNS integer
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
                    due_at = clock_timestamp(), lease_expires_at = NULL, lease_proof_hash = NULL
                WHERE j.id = lost.id;
                recovered := recovered + 1;
            END LOOP;
            RETURN recovered;
        END;
        $$
        """,
        "REVOKE ALL ON FUNCTION runtime.recover_jobs() FROM PUBLIC",
        "GRANT EXECUTE ON FUNCTION runtime.recover_jobs() TO pip_worker",
    )


def create_dispatch() -> None:
    """A due schedule makes one job for its newest period and moves on. Older missed periods are only counted."""
    op.execute(r"""
        ALTER TABLE runtime.schedule
        ADD CHECK (period_rule ~ '^daily ([01][0-9]|2[0-3]):[0-5][0-9]$'),
        ADD CHECK (now() AT TIME ZONE time_zone IS NOT NULL)
    """)
    op.execute("""
        GRANT SELECT (id, owner_id, workspace_id, kind, period_rule, time_zone, grant_id, enabled, due_at, revision),
              UPDATE (due_at)
        ON runtime.schedule TO pip_schedule_dispatcher
    """)
    op.execute("""
        GRANT INSERT (id, owner_id, workspace_id, kind, occurrence_key, period_key, schedule_id, grant_id,
                      authority_generation, privacy_generation, input_revision, input, due_at)
        ON runtime.job TO pip_schedule_dispatcher
    """)
    op.execute("""
        GRANT INSERT (id, owner_id, workspace_id, actor_kind, actor_ref, correlation_id, use_case, target_token,
                      outcome, reason_code)
        ON runtime.audit_event TO pip_schedule_dispatcher
    """)
    op.execute("""
        CREATE POLICY dispatch_read ON runtime.schedule FOR SELECT TO pip_schedule_dispatcher USING (enabled)
    """)
    op.execute("""
        CREATE POLICY dispatch_change ON runtime.schedule FOR UPDATE TO pip_schedule_dispatcher
        USING (enabled AND due_at <= clock_timestamp()) WITH CHECK (enabled AND due_at > clock_timestamp())
    """)
    op.execute("""
        CREATE POLICY dispatch_add ON runtime.job FOR INSERT TO pip_schedule_dispatcher
        WITH CHECK (state = 'queued' AND attempts = 0 AND EXISTS (
            SELECT FROM runtime.schedule AS s
            WHERE s.owner_id = job.owner_id AND s.workspace_id = job.workspace_id AND s.id = job.schedule_id
              AND s.kind = job.kind AND s.grant_id = job.grant_id AND s.enabled AND s.due_at <= clock_timestamp()
        ))
    """)
    op.execute("""
        CREATE POLICY dispatch_add ON runtime.audit_event FOR INSERT TO pip_schedule_dispatcher
        WITH CHECK (actor_kind = 'operator' AND actor_ref IS NULL AND use_case = 'schedule.missed')
    """)
    own(
        "pip_schedule_dispatcher", "runtime",
        f"""
        CREATE FUNCTION runtime.dispatch_schedules() RETURNS integer
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            candidate uuid;
            due record;
            authority record;
            local_now timestamp;
            at_time time;
            newest date;
            missed integer;
            made integer := 0;
        BEGIN
            -- Workspaces come in the order in which an account change locks them.
            FOR candidate IN
                SELECT s.id FROM runtime.schedule AS s
                WHERE s.enabled AND s.due_at <= statement_timestamp() ORDER BY s.owner_id, s.workspace_id, s.due_at, s.id
            LOOP
                SELECT * INTO authority FROM identity.lock_schedule_authority(candidate);
                -- A stopped workspace keeps its due time, so the newest period runs once the stop has ended.
                CONTINUE WHEN authority.authority_generation IS NULL;
                SELECT s.* INTO due FROM (
                    SELECT id, owner_id, workspace_id, kind, period_rule, time_zone, grant_id, due_at, revision
                    FROM runtime.schedule
                    WHERE id = candidate AND enabled AND due_at <= clock_timestamp()
                    FOR UPDATE SKIP LOCKED
                ) AS s;
                CONTINUE WHEN NOT FOUND;

                local_now := clock_timestamp() AT TIME ZONE due.time_zone;
                at_time := substr(due.period_rule, 7)::time;
                newest := local_now::date - CASE WHEN local_now::time < at_time THEN 1 ELSE 0 END;
                missed := newest - (due.due_at AT TIME ZONE due.time_zone)::date;
                INSERT INTO runtime.job (id, owner_id, workspace_id, kind, occurrence_key, period_key, schedule_id,
                    grant_id, authority_generation, privacy_generation, input_revision, input, due_at)
                VALUES (gen_random_uuid(), due.owner_id, due.workspace_id, due.kind,
                    due.id || '/' || newest || '/1', newest::text, due.id, due.grant_id,
                    authority.authority_generation, authority.privacy_generation, due.revision, '{{}}',
                    clock_timestamp())
                ON CONFLICT (owner_id, workspace_id, kind, occurrence_key) DO NOTHING;
                IF FOUND THEN
                    made := made + 1;
                END IF;
                IF missed > 0 THEN
                    INSERT INTO runtime.audit_event (id, owner_id, workspace_id, actor_kind, actor_ref, correlation_id,
                        use_case, target_token, outcome, reason_code)
                    VALUES (gen_random_uuid(), due.owner_id, due.workspace_id, 'operator', NULL, gen_random_uuid(),
                        'schedule.missed', due.id, 'failed', 'missed_' || missed);
                END IF;
                UPDATE runtime.schedule AS s SET due_at = (newest + 1 + at_time) AT TIME ZONE due.time_zone
                WHERE s.id = due.id;
            END LOOP;
            RETURN made;
        END;
        $$
        """,
        "REVOKE ALL ON FUNCTION runtime.dispatch_schedules() FROM PUBLIC",
        "GRANT EXECUTE ON FUNCTION runtime.dispatch_schedules() TO pip_worker",
    )


def grant_worker() -> None:
    """The worker sees one job: the one whose live lease it has proved in this transaction."""
    op.execute("""
        GRANT SELECT (id, period_key, input_revision, input, state, attempts, lease_token, lease_expires_at),
              UPDATE (state, result, due_at, lease_expires_at, lease_proof_hash)
        ON runtime.job TO pip_worker
    """)
    op.execute(f"CREATE POLICY lease_read ON runtime.job FOR SELECT TO pip_worker USING ({THIS_JOB.format('id')})")
    op.execute(f"""
        CREATE POLICY lease_change ON runtime.job FOR UPDATE TO pip_worker
        USING ({THIS_JOB.format('id')} AND state = 'running' AND lease_expires_at > clock_timestamp())
        WITH CHECK ({THIS_JOB.format('id')} AND state <> 'cancelled'
            AND COALESCE(lease_expires_at <= clock_timestamp() + {LEASE}, true))
    """)
    op.execute("""
        GRANT SELECT (job_id, lease_token, finished_at), INSERT (job_id, lease_token),
              UPDATE (finished_at, outcome, reason_code)
        ON runtime.attempt TO pip_worker
    """)
    for table in ("runtime.attempt", "ingest.receipt"):
        op.execute(f"CREATE POLICY lease_read ON {table} FOR SELECT TO pip_worker USING ({THIS_JOB.format('job_id')})")
    op.execute(f"""
        CREATE POLICY lease_add ON runtime.attempt FOR INSERT TO pip_worker
        WITH CHECK ({THIS_JOB.format('job_id')} AND lease_token = (SELECT j.lease_token FROM runtime.job AS j))
    """)
    op.execute(f"""
        CREATE POLICY lease_change ON runtime.attempt FOR UPDATE TO pip_worker
        USING ({THIS_JOB.format('job_id')} AND finished_at IS NULL) WITH CHECK (outcome <> 'lost')
    """)
    # The one business job reads the receipt that names it, and nothing else of an import.
    op.execute("GRANT USAGE ON SCHEMA ingest TO pip_worker")
    op.execute("GRANT SELECT (committed_count) ON ingest.receipt TO pip_worker")
