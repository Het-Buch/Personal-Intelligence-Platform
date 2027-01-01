"""Let an owner ask for an export with fresh proof, and remove old keys and abandoned previews.

There is no downgrade because what was removed cannot come back.
"""

from alembic import op


revision = "0020_exports_and_old_records"
down_revision = "0019_local_delivery"

DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
IN_SCOPE = "owner_id = (SELECT identity.scope_owner()) AND workspace_id = (SELECT identity.scope_workspace())"
CLEANER = "pip_record_cleaner"


def own(role: str, schema: str, *statements: str) -> None:
    """Create routines that belong to a role, so that row security applies to them as it does to the role."""
    op.execute(f"GRANT CREATE ON SCHEMA {schema} TO {role}")
    op.execute(f"SET LOCAL ROLE {role}")
    for statement in statements:
        op.execute(statement)
    op.execute("SET LOCAL ROLE pip_schema_owner")
    op.execute(f"REVOKE CREATE ON SCHEMA {schema} FROM {role}")


def upgrade() -> None:
    create_fresh_proof()
    create_requests()
    create_cleaning()


def create_fresh_proof() -> None:
    op.execute("GRANT SELECT (password_verified_at, code_verified_at) ON identity.session TO pip_scope_binder")
    own(
        "pip_scope_binder", "identity",
        # The bind holds the session, so only the clock can change this answer. A proof from the future means that the
        # clock was set back.
        f"""
        CREATE FUNCTION identity.scope_has_fresh_proof() RETURNS boolean LANGUAGE sql STABLE {DEFINER}
        AS $$
            SELECT COALESCE((
                SELECT LEAST(p.password_verified_at, p.code_verified_at) > clock_timestamp() - interval '5 minutes'
                   AND GREATEST(p.password_verified_at, p.code_verified_at) <= clock_timestamp()
                FROM identity.transaction_scope AS s JOIN identity.session AS p ON p.id = s.session_id
                WHERE s.backend_pid = pg_backend_pid() AND s.transaction_id = pg_current_xact_id_if_assigned()
                  AND s.expires_at > clock_timestamp()
            ), false)
        $$
        """,
        "REVOKE ALL ON FUNCTION identity.scope_has_fresh_proof() FROM PUBLIC",
        "GRANT EXECUTE ON FUNCTION identity.scope_has_fresh_proof() TO pip_api",
    )


def create_requests() -> None:
    op.execute("CREATE SCHEMA privacy")
    # The request is the handle of the export. No file is made, so nothing else has to be kept safe or removed.
    op.execute("""
        CREATE TABLE privacy.request (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            created_at timestamptz NOT NULL DEFAULT now(),
            owner_id uuid NOT NULL DEFAULT identity.scope_owner(),
            workspace_id uuid NOT NULL DEFAULT identity.scope_workspace(),
            actor_id uuid NOT NULL DEFAULT identity.scope_principal(),
            kind text NOT NULL CHECK (kind = 'export'),
            scope_token uuid NOT NULL,
            confirmed_at timestamptz NOT NULL DEFAULT clock_timestamp() CHECK (isfinite(confirmed_at)),
            expires_at timestamptz NOT NULL DEFAULT clock_timestamp() + interval '24 hours'
                CHECK (isfinite(expires_at)),
            UNIQUE (owner_id, workspace_id, id),
            FOREIGN KEY (owner_id, workspace_id) REFERENCES identity.workspace (owner_id, id),
            FOREIGN KEY (owner_id, workspace_id, actor_id)
                REFERENCES identity.membership (owner_id, workspace_id, principal_id)
        )
    """)
    op.execute("CREATE INDEX request_actor_idx ON privacy.request (owner_id, workspace_id, actor_id)")
    op.execute("""
        CREATE TRIGGER fixed BEFORE UPDATE ON privacy.request FOR EACH ROW EXECUTE FUNCTION identity.reject_change()
    """)
    op.execute("ALTER TABLE privacy.request ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY")
    op.execute("GRANT USAGE ON SCHEMA privacy TO pip_api")
    op.execute("GRANT SELECT (id, kind, scope_token, confirmed_at, expires_at), INSERT (kind, scope_token) "
               "ON privacy.request TO pip_api")
    mine = f"{IN_SCOPE} AND actor_id = (SELECT identity.scope_principal())"
    op.execute(f"CREATE POLICY scope_read ON privacy.request FOR SELECT TO pip_api USING ({mine})")
    # The source is read with the rights of the same login, so it must belong to the same workspace.
    op.execute(f"""
        CREATE POLICY scope_add ON privacy.request FOR INSERT TO pip_api
        WITH CHECK ({mine} AND identity.scope_has_fresh_proof()
                    AND EXISTS (SELECT FROM ingest.source AS s WHERE s.id = scope_token))
    """)


def create_cleaning() -> None:
    op.execute(f"GRANT USAGE ON SCHEMA runtime, ingest TO {CLEANER}")
    op.execute("CREATE INDEX batch_preview_idx ON ingest.batch (created_at) WHERE state = 'preview'")
    for table, columns in (("runtime.mutation_key", "id, expires_at"), ("ingest.batch", "id, state, created_at"),
                           ("ingest.preview_row", "batch_id, created_at, owner_id, workspace_id")):
        op.execute(f"GRANT SELECT ({columns}), DELETE ON {table} TO {CLEANER}")
        op.execute(f"CREATE POLICY clean_read ON {table} FOR SELECT TO {CLEANER} USING (true)")
    # PostgreSQL asks for a right to change a row before it locks one. The policy refuses every change.
    op.execute(f"GRANT SELECT (owner_id, workspace_id), UPDATE (id) ON ingest.batch TO {CLEANER}")
    op.execute(f"CREATE POLICY clean_lock ON ingest.batch FOR UPDATE TO {CLEANER} USING (true) WITH CHECK (false)")
    op.execute(f"CREATE POLICY clean ON runtime.mutation_key FOR DELETE TO {CLEANER} "
               "USING (expires_at <= clock_timestamp())")
    # A confirmed import and its rows are evidence. They stay, whatever the routine asks for.
    op.execute(f"CREATE POLICY clean ON ingest.batch FOR DELETE TO {CLEANER} USING (state = 'preview')")
    op.execute(f"""
        CREATE POLICY clean ON ingest.preview_row FOR DELETE TO {CLEANER}
        USING (EXISTS (SELECT FROM ingest.batch AS b WHERE b.id = batch_id AND b.state = 'preview'))
    """)
    own(
        CLEANER, "runtime",
        # Each call does a limited amount, so that a sweep never holds up the queue for long.
        f"""
        CREATE FUNCTION runtime.clear_old_records() RETURNS void
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            old record;
        BEGIN
            DELETE FROM runtime.mutation_key WHERE id IN (
                SELECT id FROM runtime.mutation_key WHERE expires_at <= clock_timestamp() LIMIT 5000);
            SELECT b.id, b.owner_id, b.workspace_id INTO old FROM ingest.batch AS b
            WHERE b.state = 'preview' AND b.created_at < clock_timestamp() - interval '24 hours'
              AND NOT EXISTS (
                  SELECT FROM ingest.preview_row AS r
                  WHERE r.owner_id = b.owner_id AND r.workspace_id = b.workspace_id AND r.batch_id = b.id
                    AND r.created_at >= clock_timestamp() - interval '24 hours')
            ORDER BY b.created_at LIMIT 1
            FOR UPDATE SKIP LOCKED;
            IF NOT FOUND THEN
                RETURN;
            END IF;
            -- A correction may have come in just before the lock. Look again now that none can.
            PERFORM FROM ingest.preview_row AS r
            WHERE r.owner_id = old.owner_id AND r.workspace_id = old.workspace_id AND r.batch_id = old.id
              AND r.created_at >= clock_timestamp() - interval '24 hours';
            IF FOUND THEN
                RETURN;
            END IF;
            DELETE FROM ingest.preview_row AS r
            WHERE r.owner_id = old.owner_id AND r.workspace_id = old.workspace_id AND r.batch_id = old.id;
            DELETE FROM ingest.batch WHERE id = old.id;
        END;
        $$
        """,
        "REVOKE ALL ON FUNCTION runtime.clear_old_records() FROM PUBLIC",
        "GRANT EXECUTE ON FUNCTION runtime.clear_old_records() TO pip_worker",
    )
