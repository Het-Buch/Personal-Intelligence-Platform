"""Queue a job with each import receipt and deliver one local notice about it, at most once.

There is no downgrade because it would delete the record of what was sent.
"""

from alembic import op


revision = "0019_local_delivery"
down_revision = "0018_lost_jobs_first"

DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
SCOPED = """
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at timestamptz NOT NULL DEFAULT now(),
    owner_id uuid NOT NULL DEFAULT identity.scope_owner(),
    workspace_id uuid NOT NULL DEFAULT identity.scope_workspace(),
    UNIQUE (owner_id, workspace_id, id),
    FOREIGN KEY (owner_id, workspace_id) REFERENCES identity.workspace (owner_id, id)"""
CODE = "text COLLATE \"C\" NOT NULL CHECK ({0} ~ '^[a-z][a-z0-9_.]{{0,63}}$')"
KEY = "text COLLATE \"C\" NOT NULL CHECK ({0} <> '' AND length({0}) <= 200)"
IN_SCOPE = "owner_id = (SELECT identity.scope_owner()) AND workspace_id = (SELECT identity.scope_workspace())"
# The live scope of this transaction, as in 0006_owner_scope.
CURRENT = """
    FROM identity.transaction_scope AS s
    WHERE s.backend_pid = pg_backend_pid() AND s.transaction_id = pg_current_xact_id_if_assigned()
      AND s.expires_at > clock_timestamp()"""
# What the job of this transaction names in its fixed input.
NAMED = "(SELECT j.input ->> '{0}' FROM runtime.job AS j WHERE j.id = (SELECT identity.scope_job()))"


def own(role: str, schema: str, *statements: str) -> None:
    """Create routines that belong to a role, so that row security applies to them as it does to the role."""
    op.execute(f"GRANT CREATE ON SCHEMA {schema} TO {role}")
    op.execute(f"SET LOCAL ROLE {role}")
    for statement in statements:
        op.execute(statement)
    op.execute("SET LOCAL ROLE pip_schema_owner")
    op.execute(f"REVOKE CREATE ON SCHEMA {schema} FROM {role}")


def fixed(table: str, columns: str, moves: str) -> None:
    """Refuse a change of these columns and every move between states that is not named."""
    before, after = (", ".join(f"{row}.{name}" for name in ("id created_at owner_id workspace_id " + columns).split())
                     for row in ("OLD", "NEW"))
    allowed = ", ".join("('{}', '{}')".format(*move.split(">")) for move in moves.split())
    op.execute(f"""
        CREATE TRIGGER fixed BEFORE UPDATE ON {table}
        FOR EACH ROW WHEN (({before}) IS DISTINCT FROM ({after}) OR (OLD.state, NEW.state) NOT IN ({allowed}))
        EXECUTE FUNCTION identity.reject_change()
    """)


def upgrade() -> None:
    create_tables()
    create_scope_defaults()
    create_rights()
    create_closing()


def create_tables() -> None:
    op.execute(f"""
        CREATE TABLE runtime.mutation_key ({SCOPED},
            operation {CODE.format("operation")},
            client_key {KEY.format("client_key")},
            request_digest bytea NOT NULL CHECK (octet_length(request_digest) = 32),
            receipt_ref uuid,
            response_kind text COLLATE "C",
            expires_at timestamptz NOT NULL DEFAULT now() + interval '30 days' CHECK (isfinite(expires_at)),
            UNIQUE (owner_id, workspace_id, operation, client_key)
        )
    """)
    op.execute("CREATE INDEX mutation_key_expiry_idx ON runtime.mutation_key (expires_at)")
    op.execute(f"""
        CREATE TABLE runtime.outbox ({SCOPED},
            event_key {KEY.format("event_key")},
            consumer {CODE.format("consumer")},
            purpose {CODE.format("purpose")},
            result_revision bigint NOT NULL CHECK (result_revision > 0),
            payload_ref {KEY.format("payload_ref")},
            state text NOT NULL DEFAULT 'pending' CHECK (state IN
                ('pending', 'released', 'delivered', 'suppressed', 'failed', 'unknown')),
            due_at timestamptz NOT NULL DEFAULT clock_timestamp() CHECK (isfinite(due_at)),
            expires_at timestamptz CHECK (isfinite(expires_at)),
            privacy_generation bigint NOT NULL CHECK (privacy_generation > 0),
            UNIQUE (owner_id, workspace_id, event_key, consumer, purpose)
        )
    """)
    op.execute("CREATE INDEX outbox_open_idx ON runtime.outbox (due_at, id) WHERE state IN ('pending', 'released')")
    op.execute(f"""
        CREATE TABLE runtime.delivery ({SCOPED},
            outbox_id uuid NOT NULL,
            attempt_no integer NOT NULL CHECK (attempt_no BETWEEN 1 AND 3),
            attempt_key uuid NOT NULL UNIQUE,
            channel text NOT NULL CHECK (channel = 'local_file'),
            state text NOT NULL DEFAULT 'released' CHECK (state IN ('released', 'delivered', 'failed', 'unknown')),
            attempted_at timestamptz NOT NULL DEFAULT clock_timestamp() CHECK (isfinite(attempted_at)),
            completed_at timestamptz CHECK (isfinite(completed_at)),
            UNIQUE (owner_id, workspace_id, outbox_id, attempt_no),
            FOREIGN KEY (owner_id, workspace_id, outbox_id) REFERENCES runtime.outbox (owner_id, workspace_id, id),
            CHECK ((completed_at IS NOT NULL) = (state IN ('delivered', 'failed')))
        )
    """)
    # A new attempt needs proof that the one before it did nothing. Only that proof makes an attempt failed.
    op.execute("""
        CREATE UNIQUE INDEX delivery_one_open ON runtime.delivery (owner_id, workspace_id, outbox_id)
        WHERE state <> 'failed'
    """)
    fixed("runtime.outbox", "event_key consumer purpose result_revision payload_ref due_at expires_at "
          "privacy_generation", "pending>released pending>suppressed pending>failed released>delivered "
          "released>unknown unknown>delivered unknown>pending unknown>failed")
    fixed("runtime.delivery", "outbox_id attempt_no attempt_key channel attempted_at",
          "released>delivered released>unknown unknown>delivered unknown>failed")
    op.execute("""
        CREATE TRIGGER fixed BEFORE UPDATE ON runtime.mutation_key FOR EACH ROW EXECUTE FUNCTION identity.reject_change()
    """)
    for table, first in (("outbox", "pending"), ("delivery", "released")):
        op.execute(f"""
            CREATE TRIGGER unused BEFORE INSERT ON runtime.{table} FOR EACH ROW WHEN (NEW.state <> '{first}')
            EXECUTE FUNCTION identity.reject_change()
        """)
    for table in ("mutation_key", "outbox", "delivery"):
        op.execute(f"ALTER TABLE runtime.{table} ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY")


def create_scope_defaults() -> None:
    """The database fills in who a new job is for and under which authority. No login can supply it."""
    own(
        "pip_scope_binder", "identity",
        f"""
        CREATE FUNCTION identity.scope_authority() RETURNS bigint LANGUAGE sql STABLE {DEFINER}
        AS $$ SELECT s.authority_generation {CURRENT} $$
        """,
        # The bind holds the control row, so this cannot change before the end of the transaction.
        f"""
        CREATE FUNCTION identity.scope_privacy() RETURNS bigint LANGUAGE sql STABLE {DEFINER}
        AS $$
            SELECT c.privacy_generation FROM policy.control AS c JOIN (
                SELECT s.owner_id, s.workspace_id {CURRENT}
            ) AS here ON c.owner_id = here.owner_id AND c.workspace_id = here.workspace_id
        $$
        """,
        "REVOKE ALL ON FUNCTION identity.scope_authority(), identity.scope_privacy() FROM PUBLIC",
        "GRANT EXECUTE ON FUNCTION identity.scope_authority(), identity.scope_privacy() TO pip_api, pip_worker",
        # A due schedule has no person. The scheduler reads that from the same default, and a scope never tells it more.
        "GRANT EXECUTE ON FUNCTION identity.scope_principal() TO pip_schedule_dispatcher",
    )
    op.execute("""
        ALTER TABLE runtime.job
            ALTER owner_id SET DEFAULT identity.scope_owner(),
            ALTER workspace_id SET DEFAULT identity.scope_workspace(),
            ALTER principal_id SET DEFAULT identity.scope_principal(),
            ALTER authority_generation SET DEFAULT identity.scope_authority(),
            ALTER privacy_generation SET DEFAULT identity.scope_privacy(),
            ALTER due_at SET DEFAULT clock_timestamp()
    """)
    op.execute("ALTER TABLE runtime.outbox ALTER privacy_generation SET DEFAULT identity.scope_privacy()")


def create_rights() -> None:
    op.execute("GRANT SELECT (operation, client_key, request_digest), "
               "INSERT (operation, client_key, request_digest, receipt_ref, response_kind) "
               "ON runtime.mutation_key TO pip_api")
    op.execute(f"CREATE POLICY scope_read ON runtime.mutation_key FOR SELECT TO pip_api USING ({IN_SCOPE})")
    op.execute(f"CREATE POLICY scope_add ON runtime.mutation_key FOR INSERT TO pip_api WITH CHECK ({IN_SCOPE})")

    # The page queues only the summary of its own receipt. The worker queues only the notice that it has just written.
    op.execute("GRANT INSERT (id, job_id) ON ingest.receipt TO pip_api")
    op.execute("GRANT INSERT (id, kind, occurrence_key, period_key, input_revision, input) "
               "ON runtime.job TO pip_api, pip_worker")
    mine = f"{IN_SCOPE} AND principal_id = (SELECT identity.scope_principal())"
    op.execute(f"""
        CREATE POLICY scope_add ON runtime.job FOR INSERT TO pip_api
        WITH CHECK ({mine} AND kind = 'import_summary')
    """)
    op.execute(f"""
        CREATE POLICY lease_add ON runtime.job FOR INSERT TO pip_worker
        WITH CHECK ({mine} AND kind = 'local_delivery')
    """)

    # Both jobs name the receipt. It leads to the one event of that receipt and to its attempts.
    event = f"{IN_SCOPE} AND event_key = 'receipt/' || {NAMED.format('receipt_id')}"
    op.execute("GRANT SELECT (id, state, expires_at, privacy_generation), "
               "INSERT (id, event_key, consumer, purpose, result_revision, payload_ref), UPDATE (state) "
               "ON runtime.outbox TO pip_worker")
    op.execute(f"CREATE POLICY lease_read ON runtime.outbox FOR SELECT TO pip_worker USING ({event})")
    op.execute(f"CREATE POLICY lease_add ON runtime.outbox FOR INSERT TO pip_worker WITH CHECK ({event})")
    op.execute(f"CREATE POLICY lease_change ON runtime.outbox FOR UPDATE TO pip_worker USING ({event})")
    tied = f"{IN_SCOPE} AND outbox_id::text = {NAMED.format('outbox_id')}"
    op.execute("GRANT SELECT (id, outbox_id, attempt_no, attempt_key, state), "
               "INSERT (id, outbox_id, attempt_no, attempt_key, channel), UPDATE (state, completed_at) "
               "ON runtime.delivery TO pip_worker")
    op.execute(f"CREATE POLICY lease_read ON runtime.delivery FOR SELECT TO pip_worker USING ({tied})")
    op.execute(f"CREATE POLICY lease_add ON runtime.delivery FOR INSERT TO pip_worker WITH CHECK ({tied})")
    op.execute(f"CREATE POLICY lease_change ON runtime.delivery FOR UPDATE TO pip_worker USING ({tied})")


def create_closing() -> None:
    """A delivery job can end without an outcome, after a recovery or three lost leases. Its notice then ends too."""
    op.execute("GRANT SELECT (id, owner_id, workspace_id, state), UPDATE (state) ON runtime.outbox "
               "TO pip_schedule_dispatcher")
    op.execute("GRANT SELECT (owner_id, workspace_id, outbox_id, state), UPDATE (state) ON runtime.delivery "
               "TO pip_schedule_dispatcher")
    for table, ends in (("outbox", "('suppressed', 'failed', 'unknown')"), ("delivery", "('unknown')")):
        op.execute(f"CREATE POLICY close_read ON runtime.{table} FOR SELECT TO pip_schedule_dispatcher USING (true)")
        op.execute(f"""
            CREATE POLICY close_change ON runtime.{table} FOR UPDATE TO pip_schedule_dispatcher
            USING (state IN ('pending', 'released')) WITH CHECK (state IN {ends})
        """)
    own(
        "pip_schedule_dispatcher", "runtime",
        f"""
        CREATE FUNCTION runtime.close_notices() RETURNS integer
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            left_open record;
            closed integer := 0;
        BEGIN
            FOR left_open IN
                SELECT o.id, o.owner_id, o.workspace_id, o.state, last.state AS job_state
                FROM runtime.outbox AS o CROSS JOIN LATERAL (
                    SELECT j.state FROM runtime.job AS j
                    WHERE j.owner_id = o.owner_id AND j.workspace_id = o.workspace_id AND j.kind = 'local_delivery'
                      AND j.occurrence_key LIKE o.id || '/%'
                    ORDER BY j.refresh_generation DESC LIMIT 1
                ) AS last
                WHERE o.state IN ('pending', 'released') AND last.state IN ('failed', 'cancelled')
                ORDER BY o.id
                FOR UPDATE OF o SKIP LOCKED
            LOOP
                -- An attempt that was released may have been sent. Nothing here can prove either.
                UPDATE runtime.delivery AS d SET state = 'unknown'
                WHERE d.owner_id = left_open.owner_id AND d.workspace_id = left_open.workspace_id
                  AND d.outbox_id = left_open.id AND d.state = 'released';
                UPDATE runtime.outbox AS o
                SET state = CASE WHEN left_open.state = 'released' THEN 'unknown'
                                 WHEN left_open.job_state = 'cancelled' THEN 'suppressed' ELSE 'failed' END
                WHERE o.id = left_open.id;
                closed := closed + 1;
            END LOOP;
            RETURN closed;
        END;
        $$
        """,
        "REVOKE ALL ON FUNCTION runtime.close_notices() FROM PUBLIC",
        "GRANT EXECUTE ON FUNCTION runtime.close_notices() TO pip_worker",
    )
