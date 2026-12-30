"""Create the import and evidence tables. A file becomes a preview first and evidence only once.

There is no downgrade because it would delete evidence.
"""

from alembic import op


revision = "0013_file_import"
down_revision = "0012_recovery_deadline"

SCOPED = """
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at timestamptz NOT NULL DEFAULT now(),
    owner_id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    UNIQUE (owner_id, workspace_id, id),
    FOREIGN KEY (owner_id, workspace_id) REFERENCES identity.workspace (owner_id, id)"""
CODE = "text COLLATE \"C\" NOT NULL CHECK ({0} ~ '^[a-z][a-z0-9_.-]{{0,63}}$')"
KEY = "text COLLATE \"C\" NOT NULL CHECK ({0} <> '' AND length({0}) <= 200)"
DIGEST = "bytea NOT NULL CHECK (octet_length({0}) = 32)"
IN_SCOPE = "owner_id = (SELECT identity.scope_owner()) AND workspace_id = (SELECT identity.scope_workspace())"


def link(columns: str, table: str, target: str = "id") -> str:
    """Refer to a row of the same owner and workspace."""
    return f"FOREIGN KEY (owner_id, workspace_id, {columns}) REFERENCES {table} (owner_id, workspace_id, {target})"


def fixed(table: str, columns: str, also: str) -> None:
    """Refuse a change of these columns, and whatever the extra condition names."""
    before, after = (", ".join(f"{row}.{name}" for name in columns.split()) for row in ("OLD", "NEW"))
    op.execute(f"""
        CREATE TRIGGER fixed BEFORE UPDATE ON {table}
        FOR EACH ROW WHEN (({before}) IS DISTINCT FROM ({after}) OR {also})
        EXECUTE FUNCTION identity.reject_change()
    """)


def upgrade() -> None:
    op.execute("CREATE SCHEMA ingest")
    op.execute("CREATE SCHEMA evidence")
    op.execute(f"""
        CREATE TABLE ingest.source ({SCOPED},
            provider {CODE.format("provider")},
            purpose {CODE.format("purpose")},
            rights_state text NOT NULL DEFAULT 'unconfirmed'
                CHECK (rights_state IN ('unconfirmed', 'confirmed', 'revoked')),
            terms_ref text CHECK (length(terms_ref) <= 2000),
            review_due_at timestamptz CHECK (isfinite(review_due_at)),
            rights_revision bigint NOT NULL DEFAULT 1 CHECK (rights_revision > 0),
            revision bigint NOT NULL DEFAULT 1 CHECK (revision > 0),
            UNIQUE (owner_id, workspace_id, provider, purpose, revision)
        )
    """)
    # Nothing keeps an original file yet, so no login can reach this table.
    op.execute(f"""
        CREATE TABLE ingest.artifact ({SCOPED},
            source_id uuid NOT NULL,
            object_ref uuid NOT NULL,
            content_hash {DIGEST.format("content_hash")},
            byte_count bigint NOT NULL CHECK (byte_count >= 0),
            media_type text NOT NULL CHECK (media_type IN ('text/csv')),
            state text NOT NULL CHECK (state IN ('staged', 'committed')),
            received_at timestamptz NOT NULL CHECK (isfinite(received_at)),
            UNIQUE (owner_id, workspace_id, object_ref),
            UNIQUE (owner_id, workspace_id, source_id, id),
            {link("source_id", "ingest.source")}
        )
    """)
    op.execute(f"""
        CREATE TABLE ingest.batch ({SCOPED},
            source_id uuid NOT NULL,
            rights_revision bigint NOT NULL CHECK (rights_revision > 0),
            artifact_id uuid,
            input_hash {DIGEST.format("input_hash")},
            actor_id uuid NOT NULL DEFAULT identity.scope_principal(),
            domain {CODE.format("domain")},
            schema_version {CODE.format("schema_version")},
            parser_version {CODE.format("parser_version")},
            preview_revision bigint NOT NULL DEFAULT 1 CHECK (preview_revision > 0),
            state text NOT NULL DEFAULT 'preview' CHECK (state IN ('preview', 'confirmed')),
            {link("source_id", "ingest.source")},
            {link("source_id, artifact_id", "ingest.artifact", "source_id, id")},
            {link("actor_id", "identity.membership", "principal_id")}
        )
    """)
    op.execute("""
        ALTER TABLE ingest.batch
            ALTER owner_id SET DEFAULT identity.scope_owner(),
            ALTER workspace_id SET DEFAULT identity.scope_workspace()
    """)
    op.execute("""
        CREATE INDEX batch_input_idx ON ingest.batch (owner_id, workspace_id, source_id, input_hash, parser_version)
    """)
    op.execute("CREATE INDEX batch_artifact_idx ON ingest.batch (owner_id, workspace_id, source_id, artifact_id)")
    op.execute("CREATE INDEX batch_actor_idx ON ingest.batch (owner_id, workspace_id, actor_id)")

    op.execute(f"""
        CREATE TABLE ingest.receipt ({SCOPED},
            batch_id uuid NOT NULL,
            preview_revision bigint NOT NULL CHECK (preview_revision > 0),
            selection_hash {DIGEST.format("selection_hash")},
            committed_count integer NOT NULL CHECK (committed_count >= 0),
            job_id uuid,
            confirmed_at timestamptz NOT NULL DEFAULT clock_timestamp() CHECK (isfinite(confirmed_at)),
            UNIQUE (owner_id, workspace_id, batch_id, preview_revision),
            UNIQUE (owner_id, workspace_id, batch_id, id),
            {link("batch_id", "ingest.batch")},
            {link("job_id", "runtime.job")}
        )
    """)
    op.execute("CREATE INDEX receipt_job_idx ON ingest.receipt (owner_id, workspace_id, job_id) WHERE job_id IS NOT NULL")

    # A correction adds a row with the next preview revision. The newest row of a line is the current one.
    op.execute(f"""
        CREATE TABLE ingest.preview_row ({SCOPED},
            batch_id uuid NOT NULL,
            row_no integer NOT NULL CHECK (row_no > 0),
            revision bigint NOT NULL CHECK (revision > 0),
            proposed jsonb NOT NULL CHECK (jsonb_typeof(proposed) = 'object' AND octet_length(proposed::text) <= 8192),
            state text NOT NULL CHECK (state IN ('proposed', 'refused', 'left_out')),
            reason text CHECK (length(reason) <= 2000),
            receipt_id uuid,
            UNIQUE (owner_id, workspace_id, batch_id, row_no, revision),
            {link("batch_id", "ingest.batch")},
            {link("batch_id, receipt_id", "ingest.receipt", "batch_id, id")},
            CHECK ((state = 'proposed') = (proposed <> '{{}}')),
            CHECK ((state = 'refused') = (reason IS NOT NULL)),
            CHECK (receipt_id IS NULL OR state = 'proposed')
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX preview_row_used_once ON ingest.preview_row (owner_id, workspace_id, batch_id, row_no)
        WHERE receipt_id IS NOT NULL
    """)
    op.execute("""
        CREATE INDEX preview_row_receipt_idx ON ingest.preview_row (owner_id, workspace_id, batch_id, receipt_id)
        WHERE receipt_id IS NOT NULL
    """)

    # Unverified: the exchange calendar, the listing and the tick size are not checked yet.
    op.execute(f"""
        CREATE TABLE evidence.observation ({SCOPED},
            source_id uuid NOT NULL,
            source_item {KEY.format("source_item")},
            subject_kind {CODE.format("subject_kind")},
            subject_key {KEY.format("subject_key")},
            effective_at timestamptz NOT NULL CHECK (isfinite(effective_at)),
            available_at timestamptz NOT NULL CHECK (isfinite(available_at)),
            ingested_at timestamptz NOT NULL DEFAULT clock_timestamp() CHECK (isfinite(ingested_at)),
            quality text NOT NULL CHECK (quality IN ('unverified', 'unverified_corrected')),
            rights_revision bigint NOT NULL CHECK (rights_revision > 0),
            payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object' AND octet_length(payload::text) <= 65536),
            content_hash {DIGEST.format("content_hash")},
            prior_id uuid,
            revision bigint NOT NULL CHECK (revision > 0),
            UNIQUE (owner_id, workspace_id, source_id, source_item, revision),
            {link("source_id", "ingest.source")},
            {link("prior_id", "evidence.observation")}
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX observation_daily_price_once ON evidence.observation
            (owner_id, workspace_id, source_id, subject_key, effective_at, revision)
        WHERE subject_kind = 'daily_price'
    """)
    op.execute("""
        CREATE INDEX observation_subject_idx ON evidence.observation
            (owner_id, workspace_id, subject_kind, subject_key, available_at)
    """)
    op.execute("""
        CREATE INDEX observation_prior_idx ON evidence.observation (owner_id, workspace_id, prior_id)
        WHERE prior_id IS NOT NULL
    """)

    scope = "id created_at owner_id workspace_id "
    fixed("ingest.batch", scope + "source_id rights_revision artifact_id input_hash actor_id domain schema_version "
          "parser_version", also="NEW.preview_revision < OLD.preview_revision OR OLD.state = 'confirmed'")
    fixed("ingest.preview_row", scope + "batch_id row_no revision proposed state reason",
          also="OLD.receipt_id IS NOT NULL")
    for table in ("ingest.receipt", "evidence.observation"):
        op.execute(f"""
            CREATE TRIGGER fixed BEFORE UPDATE ON {table} FOR EACH ROW EXECUTE FUNCTION identity.reject_change()
        """)

    op.execute("GRANT USAGE ON SCHEMA ingest, evidence TO pip_api")
    for table in ("ingest.source", "ingest.artifact", "ingest.batch", "ingest.receipt", "ingest.preview_row",
                  "evidence.observation"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY")
        if table != "ingest.artifact":
            op.execute(f"GRANT SELECT ON {table} TO pip_api")
            op.execute(f"CREATE POLICY scope_read ON {table} FOR SELECT TO pip_api USING ({IN_SCOPE})")
    # The policy checks that the owner and workspace sent with a row are the bound ones.
    for table, columns in (
        ("ingest.batch", "source_id, rights_revision, input_hash, domain, schema_version, parser_version"),
        ("ingest.receipt", "owner_id, workspace_id, batch_id, preview_revision, selection_hash, committed_count"),
        ("ingest.preview_row", "owner_id, workspace_id, batch_id, row_no, revision, proposed, state, reason"),
        ("evidence.observation", "id, owner_id, workspace_id, source_id, source_item, subject_kind, subject_key, "
                                 "effective_at, available_at, quality, rights_revision, payload, content_hash, "
                                 "prior_id, revision"),
    ):
        op.execute(f"GRANT INSERT ({columns}) ON {table} TO pip_api")
        op.execute(f"CREATE POLICY scope_add ON {table} FOR INSERT TO pip_api WITH CHECK ({IN_SCOPE})")
    for table, columns in (("ingest.batch", "preview_revision, state"), ("ingest.preview_row", "receipt_id")):
        op.execute(f"GRANT UPDATE ({columns}) ON {table} TO pip_api")
        op.execute(f"CREATE POLICY scope_change ON {table} FOR UPDATE TO pip_api USING ({IN_SCOPE})")
    # PostgreSQL asks for UPDATE before it locks a row. The check refuses every real change.
    op.execute("GRANT UPDATE (id) ON ingest.source TO pip_api")
    op.execute(f"""
        CREATE POLICY scope_lock ON ingest.source FOR UPDATE TO pip_api USING ({IN_SCOPE}) WITH CHECK (false)
    """)
