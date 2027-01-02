"""Give the journal of deletions its ID before the first account exists.

A lost checkpoint then never looks like a journal without an entry.
"""

from alembic import op


revision = "0023_journal_start"
down_revision = "0022_backup_login"

DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
FRESH = """
    IF current_setting('transaction_isolation') <> 'read committed' THEN
        RAISE EXCEPTION 'Use a read committed transaction' USING ERRCODE = '25001';
    END IF;"""
LOCK = "PERFORM pg_advisory_xact_lock(hashtextextended('identity.create_first_owner', 0));"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE privacy.journal (
            id uuid PRIMARY KEY,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp()
        )
    """)
    op.execute("CREATE UNIQUE INDEX journal_one_uq ON privacy.journal ((true))")
    op.execute("CREATE TRIGGER fixed BEFORE UPDATE ON privacy.journal FOR EACH ROW EXECUTE FUNCTION identity.reject_change()")
    op.execute("ALTER TABLE privacy.journal ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY")
    op.execute("GRANT SELECT ON privacy.journal TO pip_backup")
    op.execute("GRANT USAGE ON SCHEMA privacy TO pip_identity")
    op.execute("GRANT SELECT (id), INSERT (id) ON privacy.journal TO pip_identity")
    op.execute("CREATE POLICY identity_read ON privacy.journal FOR SELECT TO pip_identity USING (true)")
    op.execute("CREATE POLICY identity_add ON privacy.journal FOR INSERT TO pip_identity WITH CHECK (true)")
    op.execute("GRANT SELECT (id) ON privacy.journal TO pip_record_cleaner")
    op.execute("CREATE POLICY clean_read ON privacy.journal FOR SELECT TO pip_record_cleaner USING (true)")

    # Without an account there is no workspace, and so no deletion either.
    op.execute("GRANT CREATE ON SCHEMA identity TO pip_identity")
    op.execute("SET LOCAL ROLE pip_identity")
    op.execute(f"""
        CREATE FUNCTION identity.start_journal(wanted uuid) RETURNS uuid
        LANGUAGE plpgsql {DEFINER}
        AS $$
        BEGIN
            {FRESH}
            {LOCK}
            IF NOT identity.setup_is_open() THEN
                RAISE EXCEPTION 'Setup is closed' USING ERRCODE = '55000';
            END IF;
            IF wanted IS NOT NULL THEN
                INSERT INTO privacy.journal (id) VALUES (wanted) ON CONFLICT DO NOTHING;
            END IF;
            RETURN (SELECT j.id FROM privacy.journal AS j);
        END;
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION identity.start_journal(uuid) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION identity.start_journal(uuid) TO pip_setup")
    op.execute("SET LOCAL ROLE pip_schema_owner")
    op.execute("REVOKE CREATE ON SCHEMA identity FROM pip_identity")

    # The same routine as before, but the first entry takes the ID of the journal and makes none.
    op.execute("GRANT CREATE ON SCHEMA privacy TO pip_record_cleaner")
    op.execute("SET LOCAL ROLE pip_record_cleaner")
    op.execute(f"""
        CREATE OR REPLACE FUNCTION privacy.number_entry(
            wanted uuid, OUT journal uuid, OUT number bigint, OUT owner uuid, OUT workspace uuid, OUT target uuid,
            OUT cutoff text, OUT prior text
        )
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            asked record;
            last record;
            started uuid := (SELECT j.id FROM privacy.journal AS j);
        BEGIN
            SELECT r.id, r.owner_id, r.workspace_id, r.scope_token, r.state, r.confirmed_at INTO asked
            FROM privacy.request AS r WHERE r.id = wanted AND r.kind = 'deletion';
            IF asked.state = 'pending' AND NOT EXISTS (
                    SELECT FROM privacy.deletion_record AS r WHERE r.request_id = asked.id) THEN
                SELECT r.journal_id, r.journal_seq, r.digest, q.state INTO last FROM privacy.deletion_record AS r
                JOIN privacy.request AS q ON q.id = r.request_id ORDER BY r.journal_seq DESC LIMIT 1;
                IF last.state = 'pending' THEN
                    RETURN;
                END IF;
                IF started IS NULL OR last.journal_id <> started THEN
                    RAISE EXCEPTION 'The journal has not begun' USING ERRCODE = '55000';
                END IF;
                INSERT INTO privacy.deletion_record (owner_id, workspace_id, request_id, target_token, cutoff,
                    journal_id, journal_seq, prior_digest)
                VALUES (asked.owner_id, asked.workspace_id, asked.id, asked.scope_token, asked.confirmed_at,
                    started, COALESCE(last.journal_seq, 0) + 1,
                    COALESCE(last.digest, repeat('0', 64)));
            END IF;
            SELECT r.journal_id, r.journal_seq, asked.owner_id, asked.workspace_id, asked.scope_token,
                   to_char(r.cutoff AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'), r.prior_digest
            INTO journal, number, owner, workspace, target, cutoff, prior
            FROM privacy.deletion_record AS r WHERE r.request_id = asked.id;
        END;
        $$
    """)
    op.execute("SET LOCAL ROLE pip_schema_owner")
    op.execute("REVOKE CREATE ON SCHEMA privacy FROM pip_record_cleaner")
