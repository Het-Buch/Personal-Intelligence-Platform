"""Create the restricted sign-in, owner setting and permission tables.

No role can use them yet. The scope routines add the first policies and grants.
There is no downgrade because it would delete sign-in records and owner settings.
"""

from alembic import op


revision = "0002_sign_in_and_permissions"
down_revision = "0001_identity_parents"

BASE = """
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now()"""
SCOPED = BASE + """,
    owner_id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    UNIQUE (owner_id, workspace_id, id)"""
IN_WORKSPACE = "FOREIGN KEY (owner_id, workspace_id) REFERENCES identity.workspace (owner_id, id)"
REVISION = "revision bigint NOT NULL DEFAULT 1 CHECK (revision > 0)"
# Codes without an agreed list yet. The database checks their form only.
CODE = "text COLLATE \"C\" CHECK ({0} ~ '^[a-z][a-z0-9_.]{{0,63}}$')"


def upgrade() -> None:
    op.execute("CREATE SCHEMA policy")
    op.execute("REVOKE ALL ON SCHEMA policy FROM PUBLIC, pip_api")

    op.execute(f"""
        CREATE TABLE identity.membership ({SCOPED},
            principal_id uuid NOT NULL REFERENCES identity.account (id),
            role text NOT NULL CHECK (role = 'owner'),
            state text NOT NULL CHECK (state IN ('active', 'revoked')),
            revoked_at timestamptz,
            {REVISION},
            {IN_WORKSPACE},
            UNIQUE (owner_id, workspace_id, principal_id),
            UNIQUE (principal_id, id),
            CHECK (role <> 'owner' OR principal_id = owner_id),
            CHECK ((state = 'revoked') = (revoked_at IS NOT NULL))
        )
    """)
    # Sign-in looks up the membership before any scope exists, so this index is global.
    op.execute("CREATE INDEX membership_principal_state_idx ON identity.membership (principal_id, state)")

    op.execute("ALTER TABLE identity.workspace ADD UNIQUE (owner_id, id, finance_home)")
    # In PostgreSQL NaN is above every number, so an upper limit refuses it and a lower limit does not.
    op.execute(f"""
        CREATE TABLE identity.owner_setting ({SCOPED},
            finance_home boolean NOT NULL DEFAULT true CHECK (finance_home),
            stock_cap_inr numeric(20, 2) NOT NULL DEFAULT 3000 CHECK (stock_cap_inr > 0 AND stock_cap_inr <= 3000),
            reserve_months integer NOT NULL DEFAULT 3 CHECK (reserve_months >= 0),
            cash_expiry_days integer NOT NULL DEFAULT 35 CHECK (cash_expiry_days > 0),
            ipo_cap_inr numeric(20, 2) CHECK (ipo_cap_inr > 0 AND ipo_cap_inr <> 'NaN'),
            ipo_lot_cap integer CHECK (ipo_lot_cap > 0),
            time_zone text NOT NULL DEFAULT 'Asia/Kolkata' CHECK (btrim(time_zone) <> ''),
            expense_policy_confirmed boolean NOT NULL DEFAULT false,
            ipo_policy_confirmed boolean NOT NULL DEFAULT false,
            updated_at timestamptz NOT NULL DEFAULT now(),
            {REVISION},
            UNIQUE (owner_id),
            FOREIGN KEY (owner_id, workspace_id, finance_home)
                REFERENCES identity.workspace (owner_id, id, finance_home)
        )
    """)

    op.execute(f"""
        CREATE TABLE identity.factor ({BASE},
            account_id uuid NOT NULL REFERENCES identity.account (id),
            kind text NOT NULL CHECK (kind IN ('totp', 'recovery_code')),
            secret_ref uuid,
            recovery_hash text COLLATE "C" CHECK (recovery_hash ~
                '^[$]argon2id[$]v=19[$]m=[1-9][0-9]*,t=[1-9][0-9]*,p=[1-9][0-9]*[$][A-Za-z0-9+/]{{22}}[$][A-Za-z0-9+/]{{43}}$'),
            last_step bigint CHECK (last_step >= 0),
            used_at timestamptz,
            revoked_at timestamptz,
            CHECK (CASE kind
                WHEN 'totp' THEN secret_ref IS NOT NULL AND last_step IS NOT NULL
                    AND recovery_hash IS NULL AND used_at IS NULL
                ELSE recovery_hash IS NOT NULL AND secret_ref IS NULL AND last_step IS NULL
            END)
        )
    """)
    op.execute("CREATE INDEX factor_account_kind_idx ON identity.factor (account_id, kind)")
    op.execute("""
        CREATE UNIQUE INDEX factor_active_totp_uq
        ON identity.factor (account_id) WHERE kind = 'totp' AND revoked_at IS NULL
    """)

    op.execute(f"""
        CREATE TABLE identity.challenge ({BASE},
            account_id uuid NOT NULL REFERENCES identity.account (id),
            token_hash bytea NOT NULL UNIQUE CHECK (octet_length(token_hash) = 32),
            pre_session_hash bytea NOT NULL CHECK (octet_length(pre_session_hash) = 32),
            purpose text NOT NULL CHECK (purpose IN ('enrol', 'sign_in', 'step_up')),
            tries integer NOT NULL DEFAULT 0 CHECK (tries BETWEEN 0 AND 5),
            expires_at timestamptz NOT NULL,
            consumed_at timestamptz,
            CHECK (expires_at > created_at AND expires_at - created_at <= interval '5 minutes')
        )
    """)
    op.execute("CREATE INDEX challenge_account_expiry_idx ON identity.challenge (account_id, expires_at)")

    # The membership must belong to the same account as the session.
    op.execute(f"""
        CREATE TABLE identity.session ({BASE},
            account_id uuid NOT NULL REFERENCES identity.account (id),
            membership_id uuid NOT NULL,
            token_hash bytea NOT NULL UNIQUE CHECK (octet_length(token_hash) = 32),
            auth_level smallint NOT NULL CHECK (auth_level = 2),
            generation bigint NOT NULL CHECK (generation > 0),
            password_verified_at timestamptz NOT NULL,
            code_verified_at timestamptz NOT NULL,
            seen_at timestamptz NOT NULL,
            expires_at timestamptz NOT NULL,
            revoked_at timestamptz,
            FOREIGN KEY (account_id, membership_id) REFERENCES identity.membership (principal_id, id),
            CHECK (expires_at > created_at AND expires_at - created_at <= interval '12 hours')
        )
    """)
    op.execute("CREATE INDEX session_account_membership_idx ON identity.session (account_id, membership_id)")
    op.execute("""
        CREATE INDEX session_active_idx
        ON identity.session (account_id, expires_at) WHERE revoked_at IS NULL
    """)

    op.execute(f"""
        CREATE TABLE policy.control ({SCOPED},
            stopped boolean NOT NULL DEFAULT true,
            kill_generation bigint NOT NULL DEFAULT 1 CHECK (kill_generation > 0),
            privacy_generation bigint NOT NULL DEFAULT 1 CHECK (privacy_generation > 0),
            authority_generation bigint NOT NULL DEFAULT 1 CHECK (authority_generation > 0),
            {REVISION},
            {IN_WORKSPACE},
            UNIQUE (owner_id, workspace_id)
        )
    """)
    op.execute("""
        CREATE FUNCTION policy.reject_generation_decrease() RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, pg_temp
        AS $$
        BEGIN
            IF NEW.kill_generation < OLD.kill_generation
               OR NEW.privacy_generation < OLD.privacy_generation
               OR NEW.authority_generation < OLD.authority_generation THEN
                RAISE EXCEPTION 'A control generation cannot go down' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION policy.reject_generation_decrease() FROM PUBLIC, pip_api")
    op.execute("""
        CREATE TRIGGER control_generation_forward
        BEFORE UPDATE ON policy.control
        FOR EACH ROW EXECUTE FUNCTION policy.reject_generation_decrease()
    """)

    op.execute(f"""
        CREATE TABLE policy."grant" ({SCOPED},
            principal_id uuid REFERENCES identity.account (id),
            service_key {CODE.format("service_key")},
            purpose {CODE.format("purpose")} NOT NULL,
            target_kind {CODE.format("target_kind")} NOT NULL,
            target_ref uuid NOT NULL,
            valid_from timestamptz NOT NULL,
            expires_at timestamptz CHECK (expires_at > valid_from),
            revoked_at timestamptz,
            {REVISION},
            {IN_WORKSPACE},
            CHECK (num_nonnulls(principal_id, service_key) = 1)
        )
    """)
    for grantee in ("principal_id", "service_key"):
        op.execute(f"""
            CREATE UNIQUE INDEX grant_{grantee}_uq ON policy."grant"
            (owner_id, workspace_id, {grantee}, purpose, target_kind, target_ref, revision)
            WHERE {grantee} IS NOT NULL
        """)
    op.execute('CREATE INDEX grant_principal_idx ON policy."grant" (principal_id) WHERE principal_id IS NOT NULL')
    op.execute('CREATE INDEX grant_expiry_idx ON policy."grant" (owner_id, workspace_id, purpose, expires_at)')

    for table in (
        "identity.membership", "identity.owner_setting", "identity.factor", "identity.challenge",
        "identity.session", "policy.control", 'policy."grant"',
    ):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY")
        op.execute(f"REVOKE ALL ON TABLE {table} FROM PUBLIC, pip_api")
