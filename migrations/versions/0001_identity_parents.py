"""Create the restricted account and workspace parents.

There is no downgrade because it would delete every account. Until backup and restore
is built, recreate the synthetic database.
"""

from alembic import op


revision = "0001_identity_parents"
down_revision = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA identity")
    op.execute("REVOKE ALL ON SCHEMA identity FROM PUBLIC, pip_api")
    op.execute("""
        CREATE TABLE identity.account (
            id uuid PRIMARY KEY,
            created_at timestamptz NOT NULL DEFAULT now(),
            login text COLLATE "C" NOT NULL UNIQUE CHECK (login ~ '^[!-~]+$' AND login !~ '[A-Z]'),
            password_hash text COLLATE "C" NOT NULL CHECK (password_hash ~
                '^[$]argon2id[$]v=19[$]m=[1-9][0-9]*,t=[1-9][0-9]*,p=[1-9][0-9]*[$][A-Za-z0-9+/]{22}[$][A-Za-z0-9+/]{43}$'),
            state text NOT NULL CHECK (state IN ('active', 'disabled')),
            credential_generation bigint NOT NULL DEFAULT 1 CHECK (credential_generation > 0),
            revision bigint NOT NULL DEFAULT 1 CHECK (revision > 0)
        )
    """)
    op.execute("CREATE INDEX account_state_idx ON identity.account (state)")

    op.execute("""
        CREATE TABLE identity.workspace (
            id uuid PRIMARY KEY,
            created_at timestamptz NOT NULL DEFAULT now(),
            owner_id uuid NOT NULL REFERENCES identity.account (id),
            name text NOT NULL CHECK (btrim(name) <> ''),
            state text NOT NULL CHECK (state = 'active'),
            finance_home boolean NOT NULL DEFAULT false,
            revision bigint NOT NULL DEFAULT 1 CHECK (revision > 0),
            UNIQUE (owner_id, id)
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX workspace_finance_home_uq
        ON identity.workspace (owner_id) WHERE finance_home
    """)
    op.execute("""
        CREATE FUNCTION identity.reject_workspace_owner_change() RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, pg_temp
        AS $$
        BEGIN
            IF NEW.owner_id IS DISTINCT FROM OLD.owner_id THEN
                RAISE EXCEPTION 'Workspace owner is immutable' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER workspace_owner_immutable
        BEFORE UPDATE OF owner_id ON identity.workspace
        FOR EACH ROW EXECUTE FUNCTION identity.reject_workspace_owner_change()
    """)
    for table in ("account", "workspace"):
        op.execute(f"ALTER TABLE identity.{table} ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON FUNCTION identity.reject_workspace_owner_change() FROM PUBLIC, pip_api")
    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA identity FROM PUBLIC, pip_api")
