"""Add the routines that sign a person in, keep the session live and end it.

The program checks the password and the authenticator code, because neither secret is in the
database. So these routines trust the login pip_sign_in, and the API's data login cannot run them.
There is no downgrade because it would delete sessions and reset the limits.
"""

from alembic import op


revision = "0010_sign_in"
down_revision = "0009_setup_approval"

DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
REFUSE = "RAISE EXCEPTION 'Sign-in was refused' USING ERRCODE = '28000';"
# Later statements must see the current rows, so an older snapshot is refused.
FRESH = """
    IF current_setting('transaction_isolation') <> 'read committed' THEN
        RAISE EXCEPTION 'Use a read committed transaction' USING ERRCODE = '25001';
    END IF;"""


def audit(use_case: str, account: str, place: str) -> str:
    return f"""
        INSERT INTO runtime.audit_event
            (id, owner_id, workspace_id, actor_kind, actor_ref, correlation_id, use_case, outcome)
        VALUES (gen_random_uuid(), {place}.owner_id, {place}.workspace_id, 'account', {account}, request,
            '{use_case}', 'allowed');"""


def create_routines() -> None:
    # A phone proved the last accepted step, so a clock behind it was set back. No value means an unsound clock.
    op.execute(f"""
        CREATE FUNCTION identity.sound_clock() RETURNS timestamptz
        LANGUAGE sql {DEFINER}
        AS $$
            SELECT clock_timestamp() WHERE NOT EXISTS (
                SELECT FROM identity.factor WHERE last_step > floor(extract(epoch FROM clock_timestamp()) / 30)
            )
        $$
    """)
    # A try counted while the clock was wrong may have a future time. Without this it would count for years.
    op.execute(f"""
        CREATE OR REPLACE FUNCTION identity.reserve_attempt(login bytea, source bytea) RETURNS uuid
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            reserved uuid;
        BEGIN
            {FRESH}
            PERFORM pg_advisory_xact_lock(hashtextextended('identity.auth_failure', 0));
            DELETE FROM identity.auth_failure
            WHERE created_at <= clock_timestamp() - interval '15 minutes'
               OR created_at > clock_timestamp() + interval '1 minute';
            IF (SELECT count(*) FROM identity.auth_failure WHERE login_key = login) < 5
               AND (SELECT count(*) FROM identity.auth_failure WHERE source_key = source) < 5 THEN
                INSERT INTO identity.auth_failure (login_key, source_key) VALUES (login, source)
                RETURNING id INTO reserved;
            END IF;
            RETURN reserved;
        END;
        $$
    """)
    op.execute(f"""
        CREATE FUNCTION identity.sign_in_account(sought text)
        RETURNS TABLE (account_id uuid, password_hash text, generation bigint)
        LANGUAGE sql STABLE {DEFINER}
        AS $$
            SELECT a.id, a.password_hash, a.credential_generation FROM identity.account AS a
            WHERE a.login = sought AND a.state = 'active'
        $$
    """)
    # The counted try is used up here, so a proof that was not counted first opens nothing.
    op.execute(f"""
        CREATE FUNCTION identity.open_challenge(
            person uuid, verified_generation bigint, counted_try uuid, challenge_token bytea, pre_session bytea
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
            FOR SHARE;
            allowed := FOUND;
            DELETE FROM identity.auth_failure WHERE id = counted_try;
            IF NOT allowed OR NOT FOUND THEN
                {REFUSE}
            END IF;
            DELETE FROM identity.challenge WHERE account_id = person AND expires_at <= clock_timestamp();
            INSERT INTO identity.challenge (id, account_id, token_hash, pre_session_hash, purpose, expires_at)
            VALUES (gen_random_uuid(), person, sha256(challenge_token), sha256(pre_session), 'sign_in',
                asked_at + interval '5 minutes');
        END;
        $$
    """)
    # The caller commits this before it checks a code, so a crash or a parallel guess still counts.
    op.execute(f"""
        CREATE FUNCTION identity.count_code_try(challenge_token bytea, pre_session bytea)
        RETURNS TABLE (login text, secret_ref uuid)
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            person uuid;
        BEGIN
            {FRESH}
            UPDATE identity.challenge AS c SET tries = c.tries + 1
            WHERE c.token_hash = sha256(challenge_token) AND c.pre_session_hash = sha256(pre_session)
              AND c.purpose = 'sign_in' AND c.consumed_at IS NULL AND c.tries < 5
              AND c.expires_at > clock_timestamp()
            RETURNING c.account_id INTO person;
            RETURN QUERY SELECT a.login, f.secret_ref FROM identity.account AS a
            JOIN identity.factor AS f ON f.account_id = a.id AND f.kind = 'totp' AND f.revoked_at IS NULL
            WHERE a.id = person AND a.state = 'active';
        END;
        $$
    """)
    # Locks follow the documented order. Only fixed columns are read before them.
    op.execute(f"""
        CREATE FUNCTION identity.finish_sign_in(
            challenge_token bytea, pre_session bytea, counted_try uuid, proved_ref uuid, proved_step bigint,
            session_token bytea, earlier_token bytea, request uuid
        ) RETURNS void
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            started record;
            home record;
            earlier record;
            current_generation bigint;
            memberships bigint;
            used_factor uuid;
            allowed boolean;
            rotated boolean;
            locked_at timestamptz;
            last_moment timestamptz;
            checked_at timestamptz;
            current_step bigint;
        BEGIN
            {FRESH}
            SELECT c.id, c.account_id, c.created_at, c.expires_at INTO started FROM identity.challenge AS c
            WHERE c.token_hash = sha256(challenge_token) AND c.pre_session_hash = sha256(pre_session)
              AND c.purpose = 'sign_in';

            SELECT credential_generation INTO current_generation FROM identity.account
            WHERE id = started.account_id AND state = 'active'
            FOR SHARE;
            allowed := FOUND;
            PERFORM FROM identity.membership WHERE principal_id = started.account_id AND state = 'active' FOR SHARE;
            GET DIAGNOSTICS memberships = ROW_COUNT;
            SELECT id, owner_id, workspace_id INTO home FROM identity.membership
            WHERE principal_id = started.account_id AND state = 'active';
            SELECT id, account_id, membership_id, generation, seen_at, expires_at INTO earlier FROM identity.session
            WHERE token_hash = sha256(earlier_token) AND revoked_at IS NULL
            FOR UPDATE;
            PERFORM FROM identity.challenge WHERE id = started.id AND consumed_at IS NULL FOR UPDATE;
            allowed := allowed AND FOUND;
            -- After a wait PostgreSQL compares the new last_step, so one code cannot work twice.
            SELECT id INTO used_factor FROM identity.factor
            WHERE account_id = started.account_id AND kind = 'totp' AND revoked_at IS NULL
              AND secret_ref = proved_ref AND last_step < proved_step
            FOR UPDATE;
            allowed := allowed AND FOUND;
            DELETE FROM identity.auth_failure WHERE id = counted_try;
            allowed := allowed AND FOUND;
            IF NOT allowed OR memberships <> 1 THEN
                {REFUSE}
            END IF;

            -- Signing in again replaces a session that is still live and keeps its last moment.
            locked_at := clock_timestamp();
            rotated := (earlier.account_id = started.account_id AND earlier.membership_id = home.id
                AND earlier.generation = current_generation
                AND LEAST(earlier.expires_at, earlier.seen_at + interval '30 minutes') > locked_at) IS TRUE;
            last_moment := CASE WHEN rotated THEN earlier.expires_at ELSE locked_at + interval '12 hours' END;
            UPDATE identity.session SET revoked_at = locked_at WHERE id = earlier.id;
            INSERT INTO identity.session (id, account_id, membership_id, token_hash, auth_level, generation,
                password_verified_at, code_verified_at, seen_at, expires_at, prior_id)
            VALUES (gen_random_uuid(), started.account_id, home.id, sha256(session_token), 2, current_generation,
                started.created_at, locked_at, locked_at, last_moment, CASE WHEN rotated THEN earlier.id END);
            UPDATE identity.challenge SET consumed_at = locked_at WHERE id = started.id;
            UPDATE identity.factor SET last_step = proved_step WHERE id = used_factor;
            {audit('identity.sign_in', 'started.account_id', 'home')}

            -- These come last and share one time, so no wait above can carry an old proof past its deadline.
            checked_at := clock_timestamp();
            current_step := floor(extract(epoch FROM checked_at) / 30);
            IF (started.expires_at > checked_at AND last_moment > checked_at
                AND proved_step IN (current_step, current_step - 1)) IS NOT TRUE THEN
                {REFUSE}
            END IF;
        END;
        $$
    """)
    # The bind that follows decides whether the session is good. This only records its use, once a minute.
    # A locked row is in use by another request right now, so it needs no wait.
    op.execute(f"""
        CREATE FUNCTION identity.touch_session(session_token bytea) RETURNS void
        LANGUAGE sql {DEFINER}
        AS $$
            UPDATE identity.session SET seen_at = LEAST(clock_timestamp(), expires_at) WHERE id = (
                SELECT s.id FROM identity.session AS s
                JOIN identity.account AS a
                    ON a.id = s.account_id AND a.state = 'active' AND a.credential_generation = s.generation
                WHERE s.token_hash = sha256(session_token) AND s.revoked_at IS NULL
                  AND s.expires_at > clock_timestamp()
                  AND s.seen_at > clock_timestamp() - interval '30 minutes'
                  AND s.seen_at < clock_timestamp() - interval '1 minute'
                FOR NO KEY UPDATE OF s SKIP LOCKED
            )
        $$
    """)
    # Each change waits for a rotation of that session, and the next read then sees the session that replaced it.
    op.execute(f"""
        CREATE FUNCTION identity.end_session(session_token bytea, request uuid) RETURNS void
        LANGUAGE plpgsql {DEFINER}
        AS $$
        DECLARE
            first record;
            this_id uuid;
            ended boolean := false;
        BEGIN
            {FRESH}
            SELECT s.id, s.account_id, m.owner_id, m.workspace_id INTO first
            FROM identity.session AS s JOIN identity.membership AS m ON m.id = s.membership_id
            WHERE s.token_hash = sha256(session_token);
            this_id := first.id;
            WHILE this_id IS NOT NULL LOOP
                UPDATE identity.session SET revoked_at = clock_timestamp() WHERE id = this_id AND revoked_at IS NULL;
                ended := ended OR FOUND;
                SELECT id INTO this_id FROM identity.session WHERE prior_id = this_id;
            END LOOP;
            IF ended THEN
                {audit('identity.sign_out', 'first.account_id', 'first')}
            END IF;
        END;
        $$
    """)


def upgrade() -> None:
    op.execute("GRANT USAGE ON SCHEMA identity TO pip_sign_in")
    for table, rights in (
        ("identity.account", "SELECT (login, password_hash, state, credential_generation), UPDATE (id)"),
        ("identity.membership", "SELECT (id, owner_id, workspace_id, principal_id, state), UPDATE (id)"),
        ("identity.session", "SELECT, INSERT, UPDATE (seen_at, revoked_at)"),
        ("identity.challenge", "SELECT, INSERT, UPDATE (tries, consumed_at), DELETE"),
        ("identity.factor", "SELECT (id, account_id, kind, last_step, revoked_at), UPDATE (last_step)"),
    ):
        op.execute(f"GRANT {rights} ON {table} TO pip_identity")
    op.execute("CREATE POLICY identity_read ON identity.membership FOR SELECT TO pip_identity USING (true)")
    # PostgreSQL asks for UPDATE before it locks a row. The check refuses every real change.
    for table in ("account", "membership"):
        op.execute(f"""
            CREATE POLICY identity_lock ON identity.{table} FOR UPDATE TO pip_identity USING (true) WITH CHECK (false)
        """)
    op.execute("CREATE POLICY identity_change ON identity.factor FOR UPDATE TO pip_identity USING (true)")
    for table in ("session", "challenge"):
        op.execute(f"CREATE POLICY identity_all ON identity.{table} TO pip_identity USING (true)")

    op.execute("GRANT CREATE ON SCHEMA identity TO pip_identity")
    op.execute("SET LOCAL ROLE pip_identity")
    create_routines()
    routines = ", ".join((
        "identity.sign_in_account(text)", "identity.open_challenge(uuid, bigint, uuid, bytea, bytea)",
        "identity.count_code_try(bytea, bytea)",
        "identity.finish_sign_in(bytea, bytea, uuid, uuid, bigint, bytea, bytea, uuid)",
        "identity.touch_session(bytea)", "identity.end_session(bytea, uuid)", "identity.sound_clock()",
    ))
    op.execute(f"REVOKE ALL ON FUNCTION {routines} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {routines}, identity.reserve_attempt(bytea, bytea) TO pip_sign_in")
    op.execute("GRANT EXECUTE ON FUNCTION identity.sound_clock() TO pip_setup")
    op.execute("SET LOCAL ROLE pip_schema_owner")
    op.execute("REVOKE CREATE ON SCHEMA identity FROM pip_identity")
