"""Add the routines that replace a lost authenticator and that disable or enable an account.

Only the terminal program can run them. It checks the password and the recovery code, because both are Argon2id
hashes, so these routines trust the login pip_setup. There is no downgrade because it would delete sign-in records.
"""

from alembic import op


revision = "0011_recovery_and_disable"
down_revision = "0010_sign_in"

DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
REFUSE = "RAISE EXCEPTION 'Recovery was refused' USING ERRCODE = '28000';"
# Later statements must see the current rows, so an older snapshot is refused.
FRESH = """
    IF current_setting('transaction_isolation') <> 'read committed' THEN
        RAISE EXCEPTION 'Use a read committed transaction' USING ERRCODE = '25001';
    END IF;"""


def create_routines() -> None:
    op.execute(f"""
        CREATE FUNCTION identity.recovery_account(sought text)
        RETURNS TABLE (account_id uuid, password_hash text, generation bigint, secret_ref uuid,
            code_ids uuid[], code_hashes text[])
        LANGUAGE sql STABLE {DEFINER}
        AS $$
            SELECT a.id, a.password_hash, a.credential_generation,
                (SELECT f.secret_ref FROM identity.factor AS f
                 WHERE f.account_id = a.id AND f.kind = 'totp' AND f.revoked_at IS NULL),
                array_agg(c.id ORDER BY c.id), array_agg(c.recovery_hash ORDER BY c.id)
            FROM identity.account AS a JOIN identity.factor AS c ON c.account_id = a.id
            WHERE a.login = sought AND a.state = 'active'
              AND c.kind = 'recovery_code' AND c.used_at IS NULL AND c.revoked_at IS NULL
            GROUP BY a.id
        $$
    """)
    # One recovery can be open for each account. A new one replaces it. There is no page to bind, only the program.
    op.execute(f"""
        CREATE FUNCTION identity.open_recovery(
            person uuid, verified_generation bigint, counted_try uuid, challenge_token bytea
        ) RETURNS void
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            asked_at timestamptz := clock_timestamp();
            allowed boolean;
        BEGIN
            {FRESH}
            PERFORM FROM identity.account
            WHERE id = person AND state = 'active' AND credential_generation = verified_generation
            FOR NO KEY UPDATE;
            allowed := FOUND;
            DELETE FROM identity.auth_failure WHERE id = counted_try;
            IF NOT allowed OR NOT FOUND THEN
                {REFUSE}
            END IF;
            DELETE FROM identity.challenge WHERE account_id = person AND purpose = 'enrol';
            INSERT INTO identity.challenge (id, account_id, token_hash, pre_session_hash, purpose, expires_at)
            VALUES (gen_random_uuid(), person, sha256(challenge_token), sha256(challenge_token), 'enrol',
                asked_at + interval '5 minutes');
        END;
        $$
    """)
    # The caller holds the account row. This follows the documented lock order after it.
    # A new kind of credential or approval must end here too.
    op.execute(f"""
        CREATE FUNCTION identity.end_authority(person uuid, actor text, done text, stop boolean) RETURNS void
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
                SET authority_generation = authority_generation + 1, stopped = stopped OR stop, revision = revision + 1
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
    """)
    # The lock lets secret_is_linked wait for a recovery that is still being committed.
    op.execute(f"""
        CREATE FUNCTION identity.finish_recovery(
            challenge_token bytea, used_code uuid, counted_try uuid, new_ref uuid, proved_step bigint,
            recovery_hashes text[]
        ) RETURNS void
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            person uuid;
            deadline timestamptz;
            allowed boolean;
            checked_at timestamptz;
            current_step bigint;
        BEGIN
            {FRESH}
            PERFORM pg_advisory_xact_lock(hashtextextended('identity.create_first_owner', 0));
            IF (SELECT count(DISTINCT code) FROM unnest(recovery_hashes) AS code) <> 10
               OR cardinality(recovery_hashes) <> 10 THEN
                RAISE EXCEPTION 'Ten recovery codes are needed' USING ERRCODE = '23514';
            END IF;
            SELECT account_id INTO person FROM identity.challenge
            WHERE token_hash = sha256(challenge_token) AND purpose = 'enrol';
            UPDATE identity.account SET credential_generation = credential_generation + 1, revision = revision + 1
            WHERE id = person AND state = 'active';
            allowed := FOUND;
            -- The account row is locked now, so nothing else can replace or end this challenge.
            SELECT expires_at INTO deadline FROM identity.challenge
            WHERE token_hash = sha256(challenge_token) AND purpose = 'enrol';
            PERFORM identity.end_authority(person, 'account', 'identity.recovery', false);
            UPDATE identity.factor SET used_at = clock_timestamp()
            WHERE id = used_code AND account_id = person AND kind = 'recovery_code'
              AND used_at IS NULL AND revoked_at IS NULL;
            allowed := allowed AND FOUND;
            DELETE FROM identity.auth_failure WHERE id = counted_try;
            IF NOT allowed OR NOT FOUND THEN
                {REFUSE}
            END IF;
            UPDATE identity.factor SET revoked_at = clock_timestamp() WHERE account_id = person AND revoked_at IS NULL;
            INSERT INTO identity.factor (id, account_id, kind, secret_ref, last_step)
            VALUES (gen_random_uuid(), person, 'totp', new_ref, proved_step);
            INSERT INTO identity.factor (id, account_id, kind, recovery_hash)
            SELECT gen_random_uuid(), person, 'recovery_code', code FROM unnest(recovery_hashes) AS code;

            -- These come last and share one time, so no wait above can carry an old proof past its deadline.
            checked_at := clock_timestamp();
            current_step := floor(extract(epoch FROM checked_at) / 30);
            IF (deadline > checked_at AND proved_step IN (current_step, current_step - 1)) IS NOT TRUE THEN
                {REFUSE}
            END IF;
        END;
        $$
    """)
    # Both changes end old authority, so work made before either one stays refused.
    # A disable also stops the workspace, because a service job names no person. Only the signed-in owner ends a stop.
    op.execute(f"""
        CREATE FUNCTION identity.set_account_state(sought text, wanted text) RETURNS boolean
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            person uuid;
        BEGIN
            {FRESH}
            UPDATE identity.account
            SET state = wanted, credential_generation = credential_generation + 1, revision = revision + 1
            WHERE login = sought AND state <> wanted
            RETURNING id INTO person;
            IF person IS NULL THEN
                RETURN false;
            END IF;
            PERFORM identity.end_authority(person, 'operator', 'identity.account_' || wanted, wanted = 'disabled');
            RETURN true;
        END;
        $$
    """)


def upgrade() -> None:
    for table, rights in (
        ("identity.account", "UPDATE (state, credential_generation, revision), SELECT (revision)"),
        ("identity.factor", "SELECT (recovery_hash, used_at), UPDATE (used_at, revoked_at)"),
        ("policy.control", "SELECT (owner_id, workspace_id, stopped, authority_generation, revision), "
                           "UPDATE (stopped, authority_generation, revision)"),
    ):
        op.execute(f"GRANT {rights} ON {table} TO pip_identity")
    # The routines now change an account, so its policy allows that. They can set only the columns granted above.
    op.execute("DROP POLICY identity_lock ON identity.account")
    op.execute("REVOKE UPDATE (id) ON identity.account FROM pip_identity")
    op.execute("CREATE POLICY identity_read ON policy.control FOR SELECT TO pip_identity USING (true)")
    for table in ("identity.account", "policy.control"):
        op.execute(f"CREATE POLICY identity_change ON {table} FOR UPDATE TO pip_identity USING (true)")

    op.execute("GRANT CREATE ON SCHEMA identity TO pip_identity")
    op.execute("SET LOCAL ROLE pip_identity")
    create_routines()
    routines = ", ".join((
        "identity.recovery_account(text)", "identity.open_recovery(uuid, bigint, uuid, bytea)",
        "identity.finish_recovery(bytea, uuid, uuid, uuid, bigint, text[])",
        "identity.set_account_state(text, text)",
    ))
    op.execute(f"REVOKE ALL ON FUNCTION {routines}, identity.end_authority(uuid, text, text, boolean) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {routines} TO pip_setup")
    op.execute("SET LOCAL ROLE pip_schema_owner")
    op.execute("REVOKE CREATE ON SCHEMA identity FROM pip_identity")
