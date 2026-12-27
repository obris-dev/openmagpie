#!/bin/sh
#
# magpie-admin: The database: the backup, restore and import commands (import moves a
# git-checkout install in).
#
# Sourced (not run) by magpie-admin.sh: only function definitions. Uses
# HERE, MANAGE, RESTORE_DB, run.sh's helpers and ports.sh's check_ports.
# The checks core answers (migrations_ahead, accounts_exist,
# quickstart_password) exit 0 for the usual case and 3 for the one acted
# on; anything else means it couldn't tell, and its error is on screen.
# Their detail is stdout's last lines: core's logs share stdout.
#
# POSIX sh (shellcheck -s sh in pre-commit + CI).

# psql as the database's owner, on the postgres database (so the openmagpie
# database can be dropped and renamed).
psql_admin() {
    docker compose exec -T db psql -q -v ON_ERROR_STOP=1 -U openmagpie -d postgres "$@"
}

# The migrations database $1 has that this version doesn't (a dump from a
# newer OpenMagpie), one per line, in _ahead: core's migrations_ahead exits
# 3 when there are any. Returns its exit code.
newer_migrations() {
    # shellcheck disable=SC2086  # MANAGE is the command, split on purpose
    _ahead="$(docker compose run --rm --no-deps -T -e POSTGRES_DB="$1" core $MANAGE migrations_ahead)" && _rc=0 || _rc=$?
    _ahead="$(printf '%s\n' "$_ahead" | grep -E '^[A-Za-z0-9_]+\.[0-9]+_' || true)"
    return "$_rc"
}

# Drop the database a restore loads into, if it's there.
drop_side_db() {
    psql_admin -c "DROP DATABASE IF EXISTS $RESTORE_DB WITH (FORCE)" >/dev/null 2>&1 || true
}

# Replace the database with the dump in file $1 (nothing else of this
# install's running). It loads into a database of its own first and is
# swapped in only once it loaded whole and isn't from a newer version, so a
# failure leaves the database as it was. $2 says how to get back. Owners and
# grants aren't carried: this install's own user owns everything.
restore_dump() {
    load_side_db "$1" "$2"
    refuse_newer "$1" "$2"
    swap_in "$2"
}

# Load the dump in file $1 into the side database. $2 says how to get back.
load_side_db() {
    docker compose up -d --wait db || fail "The database didn't start: magpie-admin logs db says why."
    psql_admin -c "DROP DATABASE IF EXISTS $RESTORE_DB WITH (FORCE)" -c "CREATE DATABASE $RESTORE_DB OWNER openmagpie" \
        || fail "Couldn't make a database to load $1 into. $2"
    if ! docker compose exec -T db pg_restore -U openmagpie -d "$RESTORE_DB" --no-owner --no-acl --exit-on-error < "$1"; then
        drop_side_db
        fail "Couldn't load $1 (a backup of OpenMagpie's database, from Postgres 16 or older?): the database is as it was. $2"
    fi
}

# Refuse the side database when it's from a newer version (or that can't be
# told), dropping it. $1 is the dump, $2 says how to get back.
refuse_newer() {
    newer_migrations "$RESTORE_DB" && _rc=0 || _rc=$?
    case "$_rc" in
        0) ;;
        3)
            drop_side_db
            info "Its migrations this version doesn't have: $(printf '%s' "$_ahead" | tr '\n' ' ')"
            fail "$1 is from a newer OpenMagpie than this install runs ($(env_get OPENMAGPIE_VERSION .env)): upgrade this install to that version first (magpie-admin upgrade). The database is as it was. $2"
            ;;
        *)
            drop_side_db
            fail "Couldn't check which version $1 is from (magpie-admin logs core): the database is as it was. $2"
            ;;
    esac
}

# Swap the side database in for the live one. $1 says how to get back.
swap_in() {
    psql_admin \
        -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'openmagpie' AND pid <> pg_backend_pid()" \
        -c "DROP DATABASE IF EXISTS openmagpie_previous" \
        -c "ALTER DATABASE openmagpie RENAME TO openmagpie_previous" \
        -c "ALTER DATABASE $RESTORE_DB RENAME TO openmagpie" \
        -c "DROP DATABASE openmagpie_previous WITH (FORCE)" >/dev/null \
        || fail "Couldn't swap the loaded database in (magpie-admin logs db). $1"
}

# Start core and cron on the restored database (setup migrates it first),
# make sure the quickstart's well-known login isn't on the network as it
# was, then start the rest. $1, if given, says how to get back.
start_restored() {
    docker compose up -d --wait --force-recreate core cron || fail "It didn't start: magpie-admin logs setup core says why. ${1:-}"
    ask_new_quickstart_password
    check_ports
    docker compose up -d --wait || fail "It didn't start: magpie-admin logs web caddy says why."
}

# The quickstart's login, if it still has its public password, gets a new
# one here (on a terminal), or the web app isn't started.
ask_new_quickstart_password() {
    _out="$(manage quickstart_password)" && _rc=0 || _rc=$?
    _email="$(printf '%s\n' "$_out" | tail -n1)"
    case "$_rc:$_email" in
        0:*) return 0 ;;
        3:*@*) ;;
        *) fail "Couldn't check for the quickstart's login, so the web app isn't started: magpie-admin logs core says why, then magpie-admin start." ;;
    esac
    _change="magpie-admin password $_email, then magpie-admin start"
    interactive || fail "$_email still has the quickstart's password, so the web app isn't started. Change it: $_change."
    info "$_email still has the quickstart's well-known password, and this install is on your network: choose a new one."
    # shellcheck disable=SC2086  # MANAGE is the command, split on purpose
    docker compose exec core $MANAGE changepassword "$_email" < /dev/tty \
        || fail "The password wasn't changed, so the web app isn't started. Change it: $_change."
}

# A dump in this folder's backups/, named for the version it's from.
backup_name() {
    printf '%s' "$HERE/backups/${1}-$(env_get OPENMAGPIE_VERSION .env)-$(date +%Y%m%d-%H%M%S).dump"
}

cmd_backup() {
    require_docker
    load_lib
    if [ -n "${1:-}" ]; then _file="$(from_caller "$1")"; else _file="$(backup_name openmagpie)"; fi
    mkdir -p "$(dirname "$_file")"
    docker compose exec -T db pg_dump -U openmagpie -Fc openmagpie > "$_file.tmp" || { rm -f "$_file.tmp"; fail "The dump failed (is the database running? magpie-admin status)."; }
    [ -s "$_file.tmp" ] || { rm -f "$_file.tmp"; fail "The dump came out empty."; }
    mv "$_file.tmp" "$_file"
    ok "Backed up to $_file"
    info "Keep .env with it: its SECRETS_ENCRYPTION_KEY is what opens the saved secrets."
}

cmd_restore() {
    require_docker
    load_lib
    not_rotating
    [ -n "${1:-}" ] || fail "Name a backup: magpie-admin restore backups/<file>.dump"
    _dump="$(from_caller "$1")"
    [ -s "$_dump" ] || fail "$_dump isn't there (or is empty)."
    if [ "${OPENMAGPIE_CONFIRM:-}" != 1 ]; then
        interactive || fail "Restoring replaces everything in this install's database: run it on a terminal, or set OPENMAGPIE_CONFIRM=1."
        printf '  This replaces everything in the database with %s. Type restore to continue: ' "$_dump" > /dev/tty
        IFS= read -r _answer < /dev/tty || _answer=""
        [ "$_answer" = restore ] || fail "Nothing was changed."
    fi
    docker compose up -d --wait db || fail "The database didn't start: magpie-admin logs db says why."
    cmd_backup "$(backup_name before-restore)"
    stop_jobs core cron || true
    docker compose stop caddy web cron core
    restore_dump "$_dump" "magpie-admin start brings the rest back."
    start_restored
    ok "Restored $_dump (setup migrated it to this version)"
}

# Move a git-checkout install (the quickstart's dev stack) in here: its
# database, its encryption key and its settings. The old install is left
# as it was, stopped: `make up` in it brings it back.
cmd_import() {
    require_docker
    load_lib
    checkout_dir "${1:-}"
    [ -f .env ] || fail "Install this folder first: magpie-admin install."
    not_rotating
    refuse_same_project
    read_old_env
    refuse_example_key
    require_fresh
    # Before the checkout is stopped: the end of the import starts the web.
    # shellcheck disable=SC2034  # ports.sh's how_to_apply reads it
    OPENMAGPIE_IMPORT_FROM="$_old"
    check_ports

    _back="The old install is stopped, its data untouched: make up && make up-jobs in $_old bring it back."
    step "Stopping the old install's work"
    stop_old_install
    step "Copying its database"
    copy_old_database
    step "Loading it here"
    stop_jobs core cron || true
    docker compose stop caddy web cron core
    restore_dump "$_dump" "$_back To try again: magpie-admin import $_old."
    step "Carrying its settings"
    carry_settings
    start_restored "$_back"
    ok "Imported. $_back"
    telemetry_notice
    where_to_go existing
    # After its settings and database are in, so an install that turned
    # telemetry off there sends nothing.
    report_install
}

# The checkout named by $1, as a full path, in _old.
checkout_dir() {
    [ -n "$1" ] || fail "Name the checkout, e.g. magpie-admin import ~/openmagpie"
    _old="$(cd "$(from_caller "$1")" 2>/dev/null && pwd)" || fail "$1 isn't a folder."
    if [ ! -f "$_old/docker-compose.yml" ] || [ ! -f "$_old/apps/core/.env" ]; then
        fail "$_old isn't an OpenMagpie checkout with a .env (apps/core/.env)."
    fi
}

# Two installs in one compose project would share containers: refuse it.
refuse_same_project() {
    _old_project="$(cd "$_old" && docker compose config 2>/dev/null | sed -n 's/^name:[[:space:]]*//p' | head -n1)"
    [ "$_old_project" != "$(project_name)" ] \
        || fail "$_old and this install are both the compose project $_old_project: set COMPOSE_PROJECT_NAME in one of them first."
}

# The old settings as compose reads them (no CRs, no leading space or
# `export `), in the file _old_env, for both the checks and the carry.
read_old_env() {
    _old_env="$HERE/.import-env.$$"
    tr -d '\r' < "$_old/apps/core/.env" | sed -e 's/^[[:space:]]*//' -e 's/^export[[:space:]][[:space:]]*//' > "$_old_env"
    on_exit "rm -f '$_old_env'"
}

# The example key is public: an install on the network can't keep it.
refuse_example_key() {
    _old_key="$(env_get SECRETS_ENCRYPTION_KEY "$_old_env")"
    _example_key="$(tr -d '\r' < "$_old/apps/core/.env.example" 2>/dev/null | grep '^SECRETS_ENCRYPTION_KEY=' | tail -n1 | cut -d= -f2-)"
    if [ -n "$_old_key" ] && [ "$_old_key" = "$_example_key" ]; then
        fail "$_old still uses the example encryption key: run make rotate-secrets-key in it first, then import it."
    fi
}

# Import only fills a fresh install: core's accounts_exist exits 3 when it
# has any.
require_fresh() {
    docker compose up -d --wait core || fail "It didn't start: magpie-admin logs setup core says why."
    manage accounts_exist && _rc=0 || _rc=$?
    case "$_rc" in
        0) ;;
        3) fail "This install already has accounts: import only into a fresh install." ;;
        *) fail "Couldn't read this install's accounts: magpie-admin logs core says why." ;;
    esac
}

# Stop the old install's jobs, web and core, leaving its database up for
# the dump.
stop_old_install() {
    # The checkout runs its own manage.py (the default), not this install's.
    # shellcheck disable=SC2034  # lib/_lib.sh's stop_jobs reads it
    (cd "$_old" && OPENMAGPIE_MANAGE_RUN="uv run --package openmagpie-core python apps/core/manage.py" && stop_jobs core) >/dev/null 2>&1 || true
    if [ -f "$_old/Makefile" ]; then (cd "$_old" && make down-jobs) >/dev/null 2>&1 || true; fi
    (cd "$_old" && docker compose stop web core) >/dev/null 2>&1 || true
    (cd "$_old" && docker compose up -d --wait db) || fail "Couldn't start the old install's database. $_back"
}

# The old database, dumped to the file _dump; then the rest of the old
# install is stopped (its database, and helpers like flaresolverr), its
# volumes kept for a way back.
copy_old_database() {
    mkdir -p backups
    _dump="backups/import-$(date +%Y%m%d-%H%M%S).dump"
    if ! (cd "$_old" && docker compose exec -T db pg_dump -U openmagpie -Fc --no-owner --no-acl openmagpie) > "$_dump" \
        || [ ! -s "$_dump" ]; then
        rm -f "$_dump"
        fail "Couldn't dump the old database; nothing here changed. $_back"
    fi
    ok "Dumped to $_dump"
    (cd "$_old" && docker compose stop) >/dev/null 2>&1 || true
}

# Everything but what this install decides itself (its environment, secret
# key, database, addresses, cookies), so the encryption key, the LLM and any
# tuning come along.
carry_settings() {
    while IFS= read -r _line || [ -n "$_line" ]; do
        case "$_line" in "" | \#*) continue ;; esac
        case "$_line" in *=*) ;; *) continue ;; esac
        _key="${_line%%=*}"
        case "$_key" in "" | *[!A-Za-z0-9_]*) continue ;; esac
        case "$_key" in
            DJANGO_ENV | DJANGO_SECRET_KEY | DEBUG | POSTGRES_* | BASE_URL | APP_BASE_URL | MARKETING_BASE_URL \
                | ALLOWED_HOSTS | CORS_* | CSRF_* | AUTH_COOKIE_* | API_VERSION_PREFIX | EMAIL_RENDER_URL \
                | SOURCE_CHALLENGE_BYPASS_URL | OPENMAGPIE_VERSION | OPENMAGPIE_ADDRESS | OPENMAGPIE_HTTP_PORT \
                | OPENMAGPIE_HTTPS_PORT | OPENMAGPIE_DEPLOYMENT | COMPOSE_*) continue ;;
        esac
        env_set "$_key" "${_line#*=}" .env || fail "Couldn't write .env. $_back"
    done < "$_old_env"
    # A checkout from before 0.20.0 has no key: this install keeps its own.
    if grep -q '^SECRETS_ENCRYPTION_KEY=.' "$_old_env"; then
        ok "Carried its encryption key, LLM and settings"
    else
        ok "Carried its LLM and settings"
    fi
}
