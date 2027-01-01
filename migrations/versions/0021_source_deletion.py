"""Let an owner delete one source with everything that came from it.

The block comes first and never ends. Then the jobs stop, the journal gets its entry and the rows go.
There is no downgrade because what was deleted must not come back.
"""

from alembic import op


revision = "0021_source_deletion"
down_revision = "0020_exports_and_old_records"

DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
IN_SCOPE = "owner_id = (SELECT identity.scope_owner()) AND workspace_id = (SELECT identity.scope_workspace())"
CLEANER = "pip_record_cleaner"
# The receipts of a source, and the jobs that made them or name them. A source never shares them with another.
RECEIPTS = """
    SELECT r.id FROM ingest.receipt AS r JOIN ingest.batch AS b
        ON b.owner_id = r.owner_id AND b.workspace_id = r.workspace_id AND b.id = r.batch_id
    WHERE b.owner_id = asked.owner_id AND b.workspace_id = asked.workspace_id AND b.source_id = asked.scope_token"""
JOBS = f"""
    j.owner_id = asked.owner_id AND j.workspace_id = asked.workspace_id AND (
        j.input ->> 'receipt_id' IN (SELECT one.id::text FROM ({RECEIPTS}) AS one)
        OR j.id IN (SELECT r.job_id FROM ingest.receipt AS r WHERE r.id IN ({RECEIPTS})))"""
OPEN = "j.state IN ('queued', 'retry_wait', 'running')"


def own(role: str, schema: str, *statements: str) -> None:
    """Create routines that belong to a role, so that row security applies to them as it does to the role."""
    op.execute(f"GRANT CREATE ON SCHEMA {schema} TO {role}")
    op.execute(f"SET LOCAL ROLE {role}")
    for statement in statements:
        op.execute(statement)
    op.execute("SET LOCAL ROLE pip_schema_owner")
    op.execute(f"REVOKE CREATE ON SCHEMA {schema} FROM {role}")


def upgrade() -> None:
    change_tables()
    grant_cleaner()
    create_block()
    create_steps()


def change_tables() -> None:
    op.execute("""
        ALTER TABLE ingest.source DROP CONSTRAINT source_rights_state_check,
            ADD CONSTRAINT source_rights_state_check
                CHECK (rights_state IN ('unconfirmed', 'confirmed', 'revoked', 'deleted'))
    """)
    op.execute("""
        CREATE TRIGGER deleted_for_good BEFORE UPDATE ON ingest.source
        FOR EACH ROW WHEN (OLD.rights_state = 'deleted') EXECUTE FUNCTION identity.reject_change()
    """)
    # The time limit of a request is for exports only. A deletion stays as the record of what was asked.
    op.execute("""
        ALTER TABLE privacy.request DROP CONSTRAINT request_kind_check,
            ADD CONSTRAINT request_kind_check CHECK (kind IN ('export', 'deletion')),
            ADD state text NOT NULL DEFAULT 'open' CHECK (state IN ('open', 'pending', 'recorded', 'done')),
            ADD CONSTRAINT request_state_of_kind CHECK ((kind = 'export') = (state = 'open'))
    """)
    op.execute("""
        CREATE UNIQUE INDEX request_one_deletion ON privacy.request (owner_id, workspace_id, scope_token)
        WHERE kind = 'deletion'
    """)
    op.execute("CREATE INDEX request_waiting_idx ON privacy.request (confirmed_at, id) "
               "WHERE state IN ('pending', 'recorded')")
    op.execute("DROP TRIGGER fixed ON privacy.request")
    names = "id created_at owner_id workspace_id actor_id kind scope_token confirmed_at expires_at".split()
    before, after = (", ".join(f"{row}.{name}" for name in names) for row in ("OLD", "NEW"))
    op.execute(f"""
        CREATE TRIGGER fixed BEFORE UPDATE ON privacy.request
        FOR EACH ROW WHEN (({before}) IS DISTINCT FROM ({after})
            OR (OLD.state, NEW.state) NOT IN (('pending', 'recorded'), ('recorded', 'done')))
        EXECUTE FUNCTION identity.reject_change()
    """)
    op.execute("""
        CREATE TRIGGER unused BEFORE INSERT ON privacy.request
        FOR EACH ROW WHEN (NEW.state NOT IN ('open', 'pending')) EXECUTE FUNCTION identity.reject_change()
    """)
    # What the entry in the journal says. It is fixed here before the file is written, so a repeat writes the same.
    op.execute("""
        CREATE TABLE privacy.deletion_record (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            created_at timestamptz NOT NULL DEFAULT now(),
            owner_id uuid NOT NULL,
            workspace_id uuid NOT NULL,
            request_id uuid NOT NULL,
            target_token uuid NOT NULL,
            cutoff timestamptz NOT NULL CHECK (isfinite(cutoff)),
            journal_id uuid NOT NULL,
            journal_seq bigint NOT NULL UNIQUE CHECK (journal_seq > 0),
            prior_digest text NOT NULL CHECK (prior_digest ~ '^[0-9a-f]{64}$'),
            digest text CHECK (digest ~ '^[0-9a-f]{64}$'),
            completed_at timestamptz CHECK (isfinite(completed_at)),
            UNIQUE (owner_id, workspace_id, id),
            UNIQUE (owner_id, workspace_id, request_id),
            FOREIGN KEY (owner_id, workspace_id) REFERENCES identity.workspace (owner_id, id),
            FOREIGN KEY (owner_id, workspace_id, request_id)
                REFERENCES privacy.request (owner_id, workspace_id, id),
            CHECK (completed_at IS NULL OR digest IS NOT NULL)
        )
    """)
    names = ("id created_at owner_id workspace_id request_id target_token cutoff journal_id journal_seq "
             "prior_digest").split()
    before, after = (", ".join(f"{row}.{name}" for name in names) for row in ("OLD", "NEW"))
    op.execute(f"""
        CREATE TRIGGER fixed BEFORE UPDATE ON privacy.deletion_record
        FOR EACH ROW WHEN (({before}) IS DISTINCT FROM ({after})
            OR (OLD.digest IS NOT NULL AND NEW.digest IS DISTINCT FROM OLD.digest) OR OLD.completed_at IS NOT NULL)
        EXECUTE FUNCTION identity.reject_change()
    """)
    op.execute("ALTER TABLE privacy.deletion_record ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY")


def grant_cleaner() -> None:
    """The role may remove only what belongs to a deleted source. Its policies say so for each table."""
    op.execute(f"GRANT USAGE ON SCHEMA evidence, identity, privacy TO {CLEANER}")
    gone = "EXISTS (SELECT FROM ingest.source AS s WHERE s.id = source_id AND s.rights_state = 'deleted')"
    of_receipt = "EXISTS (SELECT FROM ingest.receipt AS r WHERE r.id = {} AND NOT ingest.source_is_open(r.batch_id))"
    named = "CASE WHEN pg_input_is_valid({0}, 'uuid') THEN {0}::uuid END"
    for table, columns in (
        ("ingest.source", "id, rights_state"), ("ingest.batch", "source_id"), ("ingest.preview_row", "id"),
        ("ingest.receipt", "id, owner_id, workspace_id, batch_id, job_id"),
        ("evidence.observation", "id, owner_id, workspace_id, source_id, revision"),
        ("runtime.mutation_key", "receipt_ref"), ("runtime.outbox", "id, payload_ref"),
        ("runtime.delivery", "outbox_id, attempt_key"), ("runtime.attempt", "job_id"),
        ("runtime.job", "id, owner_id, workspace_id, state, input"), ("identity.transaction_scope", "job_id"),
        ("privacy.request", "id, owner_id, workspace_id, kind, scope_token, state, confirmed_at, expires_at"),
        ("privacy.deletion_record", "request_id, cutoff, journal_id, journal_seq, prior_digest, digest"),
    ):
        op.execute(f"GRANT SELECT ({columns}) ON {table} TO {CLEANER}")
        if table not in ("ingest.batch", "ingest.preview_row", "runtime.mutation_key"):  # 0020 has made theirs.
            op.execute(f"CREATE POLICY clean_read ON {table} FOR SELECT TO {CLEANER} USING (true)")
    own(
        CLEANER, "ingest",
        # The worker may not read batches or sources. It gets a yes or a no for the receipt that it names.
        f"""
        CREATE FUNCTION ingest.source_is_open(batch uuid) RETURNS boolean LANGUAGE sql STABLE {DEFINER}
        AS $$
            SELECT EXISTS (SELECT FROM ingest.batch AS b JOIN ingest.source AS s ON s.id = b.source_id
                           WHERE b.id = batch AND s.rights_state <> 'deleted')
        $$
        """,
        "REVOKE ALL ON FUNCTION ingest.source_is_open(uuid) FROM PUBLIC",
        "GRANT EXECUTE ON FUNCTION ingest.source_is_open(uuid) TO pip_worker",
    )
    for table, purge in (
        ("ingest.batch", gone), ("ingest.preview_row", "NOT ingest.source_is_open(batch_id)"),
        ("ingest.receipt", "NOT ingest.source_is_open(batch_id)"), ("evidence.observation", gone),
        ("runtime.mutation_key", of_receipt.format("receipt_ref")),
        ("runtime.outbox", of_receipt.format(named.format("payload_ref"))),
        ("runtime.delivery",
         "EXISTS (SELECT FROM runtime.outbox AS o WHERE o.id = outbox_id AND "
         f"{of_receipt.format(named.format('o.payload_ref'))})"),
        ("runtime.job", "state IN ('done', 'failed', 'cancelled')"),
        ("runtime.attempt",
         "EXISTS (SELECT FROM runtime.job AS j WHERE j.id = job_id AND j.state IN ('done', 'failed', 'cancelled'))"),
        ("identity.transaction_scope", "job_id IS NOT NULL"),
        ("privacy.request", "kind = 'export' AND expires_at <= clock_timestamp()"),
    ):
        op.execute(f"GRANT DELETE ON {table} TO {CLEANER}")
        op.execute(f"CREATE POLICY purge ON {table} FOR DELETE TO {CLEANER} USING ({purge})")
    op.execute(f"GRANT UPDATE (state, lease_expires_at, lease_proof_hash) ON runtime.job TO {CLEANER}")
    op.execute(f"CREATE POLICY clean_cancel ON runtime.job FOR UPDATE TO {CLEANER} "
               "USING (true) WITH CHECK (state = 'cancelled')")
    op.execute(f"GRANT UPDATE (state) ON privacy.request TO {CLEANER}")
    op.execute(f"CREATE POLICY clean_move ON privacy.request FOR UPDATE TO {CLEANER} USING (kind = 'deletion')")
    op.execute("GRANT INSERT (owner_id, workspace_id, request_id, target_token, cutoff, journal_id, journal_seq, "
               f"prior_digest), UPDATE (digest, completed_at) ON privacy.deletion_record TO {CLEANER}")
    op.execute(f"CREATE POLICY clean_add ON privacy.deletion_record FOR INSERT TO {CLEANER} WITH CHECK (true)")
    op.execute(f"CREATE POLICY clean_change ON privacy.deletion_record FOR UPDATE TO {CLEANER} USING (true)")


def create_block() -> None:
    fresh = "identity.scope_has_fresh_proof()"
    op.execute("GRANT UPDATE (rights_state) ON ingest.source TO pip_api")
    op.execute(f"""
        CREATE POLICY scope_delete ON ingest.source FOR UPDATE TO pip_api
        USING ({IN_SCOPE}) WITH CHECK ({IN_SCOPE} AND rights_state = 'deleted' AND {fresh})
    """)
    op.execute("GRANT SELECT (state), INSERT (state) ON privacy.request TO pip_api")
    op.execute("DROP POLICY scope_add ON privacy.request")
    op.execute(f"""
        CREATE POLICY scope_add ON privacy.request FOR INSERT TO pip_api
        WITH CHECK ({IN_SCOPE} AND actor_id = (SELECT identity.scope_principal()) AND {fresh}
                    AND EXISTS (SELECT FROM ingest.source AS s
                                WHERE s.id = scope_token AND (s.rights_state = 'deleted') = (kind = 'deletion')))
    """)
    # From the commit of the block on, no job finds its receipt. So it makes no summary and sends no new notice.
    op.execute("DROP POLICY lease_read ON ingest.receipt")
    op.execute("GRANT SELECT (batch_id) ON ingest.receipt TO pip_worker")
    op.execute(f"""
        CREATE POLICY lease_read ON ingest.receipt FOR SELECT TO pip_worker
        USING ({IN_SCOPE} AND id = (
            SELECT CASE WHEN pg_input_is_valid(j.input ->> 'receipt_id', 'uuid')
                        THEN (j.input ->> 'receipt_id')::uuid END
            FROM runtime.job AS j
        ) AND ingest.source_is_open(batch_id))
    """)


def create_steps() -> None:
    """Each step is one short transaction of the runner. A crash between two of them changes nothing."""
    find = """
            SELECT r.id, r.owner_id, r.workspace_id, r.scope_token, r.state, r.confirmed_at INTO asked
            FROM privacy.request AS r WHERE r.id = wanted AND r.kind = 'deletion';"""
    own(
        CLEANER, "privacy",
        f"""
        CREATE FUNCTION privacy.waiting_deletions() RETURNS TABLE (request uuid, recorded boolean)
        LANGUAGE sql STABLE {DEFINER}
        AS $$
            SELECT id, state = 'recorded' FROM privacy.request
            WHERE state IN ('pending', 'recorded') ORDER BY confirmed_at, id
        $$
        """,
        # A job that this waits for can add the next job before it ends. So look again until none is open.
        f"""
        CREATE FUNCTION privacy.cancel_source(wanted uuid) RETURNS uuid[]
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            asked record;
        BEGIN
            {find}
            LOOP
                PERFORM FROM runtime.job AS j WHERE {JOBS} AND {OPEN} ORDER BY j.id FOR UPDATE;
                UPDATE runtime.job AS j SET state = 'cancelled', lease_expires_at = NULL, lease_proof_hash = NULL
                WHERE {JOBS} AND {OPEN};
                EXIT WHEN NOT EXISTS (SELECT FROM runtime.job AS j WHERE {JOBS} AND {OPEN});
            END LOOP;
            RETURN (SELECT COALESCE(array_agg(d.attempt_key), '{{}}') FROM runtime.delivery AS d
                    JOIN runtime.outbox AS o ON o.id = d.outbox_id
                    WHERE o.payload_ref IN (SELECT one.id::text FROM ({RECEIPTS}) AS one));
        END;
        $$
        """,
        # Entries follow each other without a gap. So a new one waits until the one before is in the journal.
        f"""
        CREATE FUNCTION privacy.number_entry(
            wanted uuid, OUT journal uuid, OUT number bigint, OUT owner uuid, OUT workspace uuid, OUT target uuid,
            OUT cutoff text, OUT prior text
        )
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            asked record;
            last record;
        BEGIN
            {find}
            IF asked.state = 'pending' AND NOT EXISTS (
                    SELECT FROM privacy.deletion_record AS r WHERE r.request_id = asked.id) THEN
                SELECT r.journal_id, r.journal_seq, r.digest, q.state INTO last FROM privacy.deletion_record AS r
                JOIN privacy.request AS q ON q.id = r.request_id ORDER BY r.journal_seq DESC LIMIT 1;
                IF last.state = 'pending' THEN
                    RETURN;
                END IF;
                INSERT INTO privacy.deletion_record (owner_id, workspace_id, request_id, target_token, cutoff,
                    journal_id, journal_seq, prior_digest)
                VALUES (asked.owner_id, asked.workspace_id, asked.id, asked.scope_token, asked.confirmed_at,
                    COALESCE(last.journal_id, gen_random_uuid()), COALESCE(last.journal_seq, 0) + 1,
                    COALESCE(last.digest, repeat('0', 64)));
            END IF;
            SELECT r.journal_id, r.journal_seq, asked.owner_id, asked.workspace_id, asked.scope_token,
                   to_char(r.cutoff AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'), r.prior_digest
            INTO journal, number, owner, workspace, target, cutoff, prior
            FROM privacy.deletion_record AS r WHERE r.request_id = asked.id;
        END;
        $$
        """,
        # The trigger refuses another digest than the first one.
        f"""
        CREATE FUNCTION privacy.keep_digest(wanted uuid, entry_digest text) RETURNS void
        LANGUAGE sql {DEFINER}
        AS $$ UPDATE privacy.deletion_record SET digest = entry_digest WHERE request_id = wanted $$
        """,
        f"""
        CREATE FUNCTION privacy.set_recorded(wanted uuid) RETURNS void
        LANGUAGE sql {DEFINER}
        AS $$ UPDATE privacy.request SET state = 'recorded' WHERE id = wanted AND state = 'pending' $$
        """,
        # Rows go in parts. What leads from an import to its jobs and notices goes together with that import.
        f"""
        CREATE FUNCTION privacy.purge_source(wanted uuid, most integer) RETURNS boolean
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            asked record;
            old uuid[];
            jobs uuid[];
            receipts uuid[];
        BEGIN
            {find}
            IF asked.state IS DISTINCT FROM 'recorded' THEN
                RETURN false;
            END IF;
            DELETE FROM ingest.preview_row WHERE id IN (
                SELECT p.id FROM ingest.batch AS b JOIN ingest.preview_row AS p
                    ON p.owner_id = b.owner_id AND p.workspace_id = b.workspace_id AND p.batch_id = b.id
                WHERE b.owner_id = asked.owner_id AND b.workspace_id = asked.workspace_id
                  AND b.source_id = asked.scope_token LIMIT most);
            IF FOUND THEN
                RETURN true;
            END IF;
            -- A newer revision refers to the one before, so the newest go first.
            DELETE FROM evidence.observation WHERE id IN (
                SELECT o.id FROM evidence.observation AS o
                WHERE o.owner_id = asked.owner_id AND o.workspace_id = asked.workspace_id
                  AND o.source_id = asked.scope_token ORDER BY o.revision DESC LIMIT most);
            IF FOUND THEN
                RETURN true;
            END IF;
            old := ARRAY(SELECT b.id FROM ingest.batch AS b
                WHERE b.owner_id = asked.owner_id AND b.workspace_id = asked.workspace_id
                  AND b.source_id = asked.scope_token LIMIT LEAST(most, 500));
            IF cardinality(old) = 0 THEN
                UPDATE privacy.deletion_record SET completed_at = clock_timestamp() WHERE request_id = asked.id;
                UPDATE privacy.request SET state = 'done' WHERE id = asked.id;
                RETURN false;
            END IF;
            receipts := ARRAY(SELECT r.id FROM ingest.receipt AS r
                WHERE r.owner_id = asked.owner_id AND r.workspace_id = asked.workspace_id AND r.batch_id = ANY (old));
            jobs := ARRAY(SELECT j.id FROM runtime.job AS j
                WHERE j.owner_id = asked.owner_id AND j.workspace_id = asked.workspace_id AND (
                    j.input ->> 'receipt_id' = ANY (receipts::text[])
                    OR j.id IN (SELECT r.job_id FROM ingest.receipt AS r WHERE r.id = ANY (receipts)))
                ORDER BY j.id FOR UPDATE);
            DELETE FROM runtime.attempt WHERE job_id = ANY (jobs);
            DELETE FROM runtime.delivery WHERE outbox_id IN (
                SELECT o.id FROM runtime.outbox AS o WHERE o.payload_ref = ANY (receipts::text[]));
            DELETE FROM runtime.outbox WHERE payload_ref = ANY (receipts::text[]);
            DELETE FROM runtime.mutation_key WHERE receipt_ref = ANY (receipts);
            DELETE FROM identity.transaction_scope WHERE job_id = ANY (jobs);
            DELETE FROM ingest.receipt WHERE id = ANY (receipts);
            DELETE FROM runtime.job WHERE id = ANY (jobs);
            DELETE FROM ingest.batch WHERE id = ANY (old);
            RETURN true;
        END;
        $$
        """,
        f"""
        CREATE FUNCTION privacy.clear_ended_exports() RETURNS void LANGUAGE sql {DEFINER}
        AS $$ DELETE FROM privacy.request WHERE kind = 'export' AND expires_at <= clock_timestamp() $$
        """,
        *(f"{action} ON FUNCTION privacy.{routine} {end}" for routine in (
            "waiting_deletions()", "cancel_source(uuid)", "number_entry(uuid)", "keep_digest(uuid, text)",
            "set_recorded(uuid)", "purge_source(uuid, integer)", "clear_ended_exports()")
          for action, end in (("REVOKE ALL", "FROM PUBLIC"), ("GRANT EXECUTE", "TO pip_worker"))),
    )
    op.execute("GRANT USAGE ON SCHEMA privacy TO pip_worker")
