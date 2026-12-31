"""Let the signed-in owner stop and restart automation, and remake waiting jobs whose authority has passed.

There is no downgrade because a job made again could then run under an earlier rule.
"""

from alembic import op


revision = "0015_stops_and_refresh"
down_revision = "0014_job_runner"

DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
IN_SCOPE = "owner_id = (SELECT identity.scope_owner()) AND workspace_id = (SELECT identity.scope_workspace())"
REFUSE = "RAISE EXCEPTION 'The change was refused' USING ERRCODE = '28000';"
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
    create_switch()
    create_refresh()
    # A job that is made again has a new ID and the same input, so the input names the receipt.
    op.execute("DROP POLICY lease_read ON ingest.receipt")
    op.execute(f"""
        CREATE POLICY lease_read ON ingest.receipt FOR SELECT TO pip_worker
        USING ({IN_SCOPE} AND id = (SELECT (j.input ->> 'receipt_id')::uuid FROM runtime.job AS j))
    """)


def create_switch() -> None:
    op.execute("GRANT USAGE ON SCHEMA policy TO pip_api")
    op.execute("GRANT SELECT (stopped, revision) ON policy.control TO pip_api")
    op.execute(f"CREATE POLICY scope_read ON policy.control FOR SELECT TO pip_api USING ({IN_SCOPE})")
    op.execute("GRANT SELECT (kill_generation), UPDATE (kill_generation) ON policy.control TO pip_identity")
    own(
        "pip_identity", "identity",
        # A disable is a stop too, so it now advances the same generation. Nothing else here is new.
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
                SET authority_generation = authority_generation + 1, kill_generation = kill_generation + stop::integer,
                    stopped = stopped OR stop, revision = revision + 1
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
        # A stop needs a live session only, so that nothing delays it. A restart also needs both proofs of the last
        # five minutes and the revision that the person saw.
        f"""
        CREATE FUNCTION identity.set_automation(
            session_token bytea, stop boolean, seen_revision bigint, request uuid,
            OUT outcome text, OUT current_revision bigint
        )
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            held record;
            switch record;
            allowed boolean;
            used_at timestamptz;
            checked_at timestamptz;
            deadline timestamptz;
        BEGIN
            IF current_setting('transaction_isolation') <> 'read committed' THEN
                RAISE EXCEPTION 'Use a read committed transaction' USING ERRCODE = '25001';
            END IF;
            SELECT s.id, s.account_id, s.membership_id, s.generation, s.expires_at, m.owner_id, m.workspace_id,
                   LEAST(s.password_verified_at, s.code_verified_at) AS first_proof,
                   GREATEST(s.password_verified_at, s.code_verified_at) AS last_proof
            INTO held FROM identity.session AS s JOIN identity.membership AS m ON m.id = s.membership_id
            WHERE s.token_hash = sha256(session_token);

            PERFORM FROM identity.account
            WHERE id = held.account_id AND state = 'active' AND credential_generation = held.generation
            FOR SHARE;
            allowed := FOUND;
            SELECT stopped, revision INTO switch FROM policy.control
            WHERE owner_id = held.owner_id AND workspace_id = held.workspace_id
            FOR UPDATE;
            allowed := allowed AND FOUND;
            PERFORM FROM identity.membership WHERE id = held.membership_id AND state = 'active' FOR SHARE;
            allowed := allowed AND FOUND;
            SELECT seen_at INTO used_at FROM identity.session WHERE id = held.id AND revoked_at IS NULL FOR SHARE;
            allowed := allowed AND FOUND;

            checked_at := clock_timestamp();
            deadline := LEAST(held.expires_at, used_at + interval '30 minutes');
            IF NOT allowed OR deadline <= checked_at THEN
                {REFUSE}
            END IF;
            current_revision := switch.revision;
            IF NOT stop THEN
                -- A proof from the future means that the clock was set back.
                IF held.first_proof <= checked_at - interval '5 minutes' OR held.last_proof > checked_at THEN
                    outcome := 'old_proof';
                    RETURN;
                END IF;
                IF switch.revision IS DISTINCT FROM seen_revision THEN
                    outcome := 'changed';
                    RETURN;
                END IF;
                deadline := LEAST(deadline, held.first_proof + interval '5 minutes');
            END IF;
            outcome := 'done';
            IF switch.stopped <> stop THEN
                UPDATE policy.control
                SET stopped = stop, kill_generation = kill_generation + stop::integer,
                    authority_generation = authority_generation + stop::integer, revision = revision + 1
                WHERE owner_id = held.owner_id AND workspace_id = held.workspace_id
                RETURNING revision INTO current_revision;
                INSERT INTO runtime.audit_event
                    (id, owner_id, workspace_id, actor_kind, actor_ref, correlation_id, use_case, outcome)
                VALUES (gen_random_uuid(), held.owner_id, held.workspace_id, 'account', held.account_id, request,
                    CASE WHEN stop THEN 'automation.stop' ELSE 'automation.restart' END, 'allowed');
            END IF;
            -- The last step, so that no wait above can carry an old proof past its deadline.
            IF deadline <= clock_timestamp() THEN
                {REFUSE}
            END IF;
        END;
        $$
        """,
        "REVOKE ALL ON FUNCTION identity.set_automation(bytea, boolean, bigint, uuid) FROM PUBLIC",
        "GRANT EXECUTE ON FUNCTION identity.set_automation(bytea, boolean, bigint, uuid) TO pip_sign_in",
    )


def create_refresh() -> None:
    """One waiting job for each transaction, because two accounts in one could reverse the lock order."""
    own(
        "pip_scope_binder", "identity",
        # Locks account, control and then membership or grant. The caller locks the job after them.
        f"""
        CREATE FUNCTION identity.lock_passed_job(
            OUT job_id uuid, OUT remake boolean, OUT current_authority bigint
        )
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            found_row record;
            same_privacy boolean;
        BEGIN
            SELECT j.id, j.owner_id, j.workspace_id, j.kind, j.principal_id, j.grant_id, j.privacy_generation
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
            SELECT c.authority_generation, c.privacy_generation = found_row.privacy_generation
            INTO current_authority, same_privacy FROM policy.control AS c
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
            job_id := found_row.id;
        END;
        $$
        """,
        "REVOKE ALL ON FUNCTION identity.lock_passed_job() FROM PUBLIC",
        "GRANT EXECUTE ON FUNCTION identity.lock_passed_job() TO pip_schedule_dispatcher",
    )
    op.execute("""
        GRANT SELECT (period_key, refresh_generation, schedule_id, principal_id, grant_id, privacy_generation,
                      input_revision, input, priority, due_at),
              INSERT (refresh_generation, principal_id, priority)
        ON runtime.job TO pip_schedule_dispatcher
    """)
    op.execute(f"""
        CREATE POLICY refresh_cancel ON runtime.job FOR UPDATE TO pip_schedule_dispatcher
        USING ({WAITING}) WITH CHECK (state = 'cancelled')
    """)
    op.execute("""
        CREATE POLICY refresh_add ON runtime.job FOR INSERT TO pip_schedule_dispatcher
        WITH CHECK (state = 'queued' AND attempts = 0 AND EXISTS (
            SELECT FROM runtime.job AS old
            WHERE old.owner_id = job.owner_id AND old.workspace_id = job.workspace_id AND old.kind = job.kind
              AND old.state = 'cancelled' AND old.refresh_generation = job.refresh_generation - 1
              AND old.period_key = job.period_key AND old.input = job.input
              AND old.principal_id IS NOT DISTINCT FROM job.principal_id
              AND old.grant_id IS NOT DISTINCT FROM job.grant_id
              AND old.privacy_generation = job.privacy_generation
        ))
    """)
    own(
        "pip_schedule_dispatcher", "runtime",
        rf"""
        CREATE FUNCTION runtime.refresh_job() RETURNS boolean
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            passed record;
            earlier record;
        BEGIN
            SELECT * INTO passed FROM identity.lock_passed_job();
            SELECT j.id, j.owner_id, j.workspace_id, j.kind, j.occurrence_key, j.period_key, j.refresh_generation,
                   j.schedule_id, j.principal_id, j.grant_id, j.privacy_generation, j.input_revision, j.input,
                   j.priority, j.due_at
            INTO earlier FROM runtime.job AS j
            WHERE j.id = passed.job_id AND j.{WAITING}
            FOR UPDATE SKIP LOCKED;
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
                    earlier.input_revision, earlier.input, earlier.priority, earlier.due_at);
            END IF;
            RETURN true;
        END;
        $$
        """,
        "REVOKE ALL ON FUNCTION runtime.refresh_job() FROM PUBLIC",
        "GRANT EXECUTE ON FUNCTION runtime.refresh_job() TO pip_worker",
    )
