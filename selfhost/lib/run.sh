#!/bin/sh
#
# magpie-admin: Running it: what every command needs (an install here, Docker, the
# helpers in lib/_lib.sh), and the start, stop, restart, status, logs and
# password commands.
#
# Sourced (not run) by magpie-admin.sh: only function definitions. Uses
# HERE, MANAGE and the output helpers.
#
# POSIX sh (shellcheck -s sh in pre-commit + CI).

# This install's compose project (its containers and volumes are named for it).
project_name() {
    [ -z "${COMPOSE_PROJECT_NAME:-}" ] || { printf '%s' "$COMPOSE_PROJECT_NAME"; return; }
    sed -n 's/^name:[[:space:]]*//p' compose.yaml | head -n1
}

require_docker() {
    command -v docker >/dev/null 2>&1 || fail "Docker is required: https://docs.docker.com/engine/install/"
    docker compose version >/dev/null 2>&1 || fail "Docker Compose v2 is required (the 'docker compose' command)."
    docker info >/dev/null 2>&1 || fail "Docker isn't running (or this user can't reach it): start it, then run this again."
    # The images are published for these (scripts/ci/image-platforms.sh).
    _arch="$(docker version --format '{{.Server.Arch}}' 2>/dev/null || true)"
    case "$_arch" in
        amd64 | arm64) ;;
        "") fail "Docker didn't say which architecture it runs: OpenMagpie runs on amd64 and arm64." ;;
        *) fail "OpenMagpie runs on amd64 and arm64, and this Docker runs $_arch." ;;
    esac
}

# This machine's address on its network, for the line that says where to go.
this_address() {
    _addr="$(hostname -I 2>/dev/null | awk '{print $1}')"
    [ -n "$_addr" ] || _addr="$(ipconfig getifaddr en0 2>/dev/null || true)"
    [ -n "$_addr" ] || _addr="<this machine's address>"
    printf '%s' "$_addr"
}

# The quickstart's helpers, then this install's own versions of the two
# that assume a checkout: defined after sourcing, so they're the ones used.
load_lib() {
    [ -f lib/_lib.sh ] || fail "This folder isn't an OpenMagpie install (no lib/_lib.sh)."
    # Core and cron see this folder read-only (/install) to check for a key
    # change's pending key in run/. They run as their own user, so both are
    # made enterable, not listable (711); the key itself stays owner-only.
    mkdir -p run
    [ -w run ] || fail "$HERE/run belongs to another user. Make it yours: sudo chown \"$(id -un)\" \"$HERE/run\", then run this again."
    chmod 711 run
    chmod go+x . 2>/dev/null || true
    # shellcheck source=/dev/null
    . ./lib/_lib.sh
    # shellcheck source=/dev/null
    . ./lib/_engine.sh

    # Core runs the image as built: never re-sync its environment.
    # shellcheck disable=SC2317,SC2329  # replaces lib/_lib.sh's; data.sh and keys.sh call it
    manage() {
        # shellcheck disable=SC2086  # MANAGE is the command, split on purpose
        docker compose exec -T core $MANAGE "$@"
    }

    # The LLM check, in core's container (this folder has no checkout): with
    # the install's .env, so an address on localhost is called where core
    # will (LLM_LOCALHOST_ALIAS). The key comes in LLM_CHECK_KEY. `compose
    # run` makes every volume the project names, the database's too, though
    # it never starts: one it made is removed after, so an install stopped
    # here leaves no database behind for the next one to refuse.
    # shellcheck disable=SC2317,SC2329  # lib/_engine.sh calls it
    engine_check_run() {
        _db_volume="$(project_name)_pgdata"
        _had_db=0
        docker volume inspect "$_db_volume" >/dev/null 2>&1 && _had_db=1
        _rc=0
        # shellcheck disable=SC2086  # MANAGE is the command, split on purpose
        docker compose run --rm --no-deps -T -e LLM_CHECK_KEY core $MANAGE check_llm "$1" < /dev/null || _rc=$?
        [ "$_had_db" = 1 ] || docker volume rm "$_db_volume" >/dev/null 2>&1 || true
        return "$_rc"
    }
}

# The install has started before (its .env names a version).
install_finished() {
    [ -n "$(sed -n 's/^OPENMAGPIE_VERSION=//p' .env 2>/dev/null)" ]
}

# The address the install is opened at.
install_url() {
    _site="$(env_get OPENMAGPIE_ADDRESS .env)"
    case "$_site" in
        "" | :*)
            _url="http://$(this_address)"
            [ "$(http_port)" = 80 ] || _url="$_url:$(http_port)"
            printf '%s' "$_url"
            ;;
        *) printf '%s' "https://$_site" ;;
    esac
}

# Every command but install needs a finished install in this folder.
require_install() {
    require_docker
    load_lib
    [ -f .env ] || fail "No .env here: run magpie-admin install first."
}

# And most need one that has started before.
require_started() {
    require_install
    install_finished || fail "This install hasn't started yet: run its install again (sh \"$HERE/magpie-admin.sh\" install vX.Y.Z, the release it's installing)."
}

# Start it, applying any change to .env (compose recreates only the
# services whose settings changed).
cmd_start() {
    require_started
    not_rotating
    check_ports
    info "Starting..."
    # Compose's progress only when it fails: then it says which service.
    _out="$(docker compose up -d --wait 2>&1)" || {
        printf '%s\n' "$_out" >&2
        fail "It didn't start: magpie-admin logs says why."
    }
    # A service whose profile was turned off (COMPOSE_PROFILES unset) keeps
    # running past an up: stopped here.
    _wanted="$(docker compose config --services 2>/dev/null)"
    [ -n "$_wanted" ] && for _svc in $(docker compose ps --services --status running 2>/dev/null); do
        printf '%s\n' "$_wanted" | grep -qx "$_svc" || docker compose stop "$_svc" >/dev/null 2>&1 || true
    done
    ok "Running at $(install_url)"
}

cmd_stop() {
    require_started
    info "Stopping (passes still running are asked to finish first)..."
    stop_jobs core cron || true
    docker compose stop >/dev/null 2>&1 || fail "It didn't stop: magpie-admin status says what's still running."
    ok "Stopped. The data stays; magpie-admin start brings it back."
}

cmd_restart() {
    require_started
    not_rotating
    info "Stopping (passes still running are asked to finish first)..."
    stop_jobs core cron || true
    docker compose stop >/dev/null 2>&1 || fail "It didn't stop: magpie-admin status says what's still running."
    cmd_start
}

# Each service and how it is, then the version and the address.
cmd_status() {
    require_install
    if [ -z "$(env_get OPENMAGPIE_VERSION .env)" ]; then
        info "This install hasn't started yet: run its install again (sh \"$HERE/magpie-admin.sh\" install)."
        return 0
    fi
    # One line per container, its fields split by | (health is empty for
    # a service without a health check).
    _ps="$(docker compose ps --all --format '{{.Service}}|{{.State}}|{{.Health}}|{{.ExitCode}}' 2>/dev/null || true)"
    printf '\n'
    for _svc in $(docker compose config --services 2>/dev/null); do
        _line="$(printf '%s\n' "$_ps" | awk -F'|' -v s="$_svc" '$1 == s { print; exit }')"
        _state="$(printf '%s' "$_line" | cut -d'|' -f2)"
        _health="$(printf '%s' "$_line" | cut -d'|' -f3)"
        _code="$(printf '%s' "$_line" | cut -d'|' -f4)"
        case "$_svc:$_state" in
            *:) _say="not started" ;;
            setup:exited) if [ "$_code" = 0 ]; then _say="done"; else _say="failed (magpie-admin logs setup)"; fi ;;
            *:running) _say="running${_health:+, $_health}" ;;
            *:exited) _say="stopped" ;;
            *) _say="$_state" ;;
        esac
        printf '  %-10s %s\n' "$_svc" "$_say"
    done
    printf '\n  %-10s %s\n' "version" "$(env_get OPENMAGPIE_VERSION .env)"
    printf '  %-10s %s\n\n' "open at" "$(install_url)"
    [ ! -f "$ROTATING_KEY_FILE" ] || info "A change of the encryption key didn't finish: magpie-admin rotate-key finishes it."
}

# Follow the services' logs, the last 100 lines of each first: all of
# them, or the ones named. --no-follow prints and stops; other arguments go
# to docker compose logs as they are (--since 10m, --tail 500).
cmd_logs() {
    require_started
    _follow=1
    for _arg in "$@"; do
        shift
        if [ "$_arg" = --no-follow ]; then _follow=0; else set -- "$@" "$_arg"; fi
    done
    if [ "$_follow" = 1 ]; then
        exec docker compose logs --follow --tail 100 "$@"
    fi
    exec docker compose logs --tail 100 "$@"
}

# Change an account's password, asked for on the terminal.
cmd_password() {
    require_started
    [ -n "${1:-}" ] || fail "Name the account: magpie-admin password you@example.com"
    interactive || fail "Run it on a terminal: it asks for the new password."
    [ -n "$(docker compose ps -q --status running core 2>/dev/null)" ] \
        || fail "The API (core) isn't running: magpie-admin status says why; magpie-admin start, then this again."
    # shellcheck disable=SC2086  # MANAGE is the command, split on purpose
    docker compose exec core $MANAGE changepassword "$1" < /dev/tty || fail "The password wasn't changed."
    ok "Changed the password for $1"
}
