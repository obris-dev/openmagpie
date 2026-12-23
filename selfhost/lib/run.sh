# shellcheck shell=sh
# magpie-admin: Running it: what every command needs, and starting, stopping and watching it.
# Sourced by magpie-admin.sh, which sets HERE, the colors, the output
# helpers and the other shared names this uses.

# This install's compose project (its containers and volumes are named for it).
project_name() {
    [ -z "${COMPOSE_PROJECT_NAME:-}" ] || { printf '%s' "$COMPOSE_PROJECT_NAME"; return; }
    sed -n 's/^name:[[:space:]]*//p' compose.yaml | head -n1
}

# Version $1's core and web images, per compose file $2: pulled, then
# checked present (pull failures aren't fatal on their own: an image built
# on this machine, a test build, is there without a registry).
get_images() {
    OPENMAGPIE_VERSION="$1" docker compose -f "$2" --project-directory "$HERE" pull --quiet --ignore-pull-failures || true
    for _image in core web; do
        docker image inspect "ghcr.io/obris-dev/openmagpie-$_image:$1" >/dev/null 2>&1 || return 1
    done
}

require_docker() {
    command -v docker >/dev/null 2>&1 || fail "Docker is required: https://docs.docker.com/engine/install/"
    docker compose version >/dev/null 2>&1 || fail "Docker Compose v2 is required (the 'docker compose' command)."
    docker info >/dev/null 2>&1 || fail "Docker isn't running (or this user can't reach it): start it, then run this again."
}

# This machine's address on its network, for the line that says where to go.
this_address() {
    _addr="$(hostname -I 2>/dev/null | awk '{print $1}')"
    [ -n "$_addr" ] || _addr="$(ipconfig getifaddr en0 2>/dev/null || true)"
    [ -n "$_addr" ] || _addr="<this machine's address>"
    printf '%s' "$_addr"
}

# The install has started before (its .env names a version).
install_finished() {
    [ -n "$(sed -n 's/^OPENMAGPIE_VERSION=//p' .env 2>/dev/null)" ]
}

# Where to go next: the address, the CLI, magpie-admin. $1 is "new" (no
# account yet) or "existing" (an upgrade, an import).
where_to_go() {
    _url="$(install_url)"
    printf '\n%s\n\n' "${BOLD}OpenMagpie is running at ${_url}${NC}"
    if [ "$1" = existing ]; then
        info "Open that address in a browser and sign in with your existing account."
    else
        info "Open that address in a browser to create your account."
    fi
    printf '\n'
    info "From the command line, on any machine that can reach it:"
    info "  pipx install openmagpie"
    info "  magpie --server ${_url} auth login"
    printf '\n'
    info "Manage this install (upgrades, settings, backups, logs) with magpie-admin:"
    info "  magpie-admin status   see what's running"
    info "  magpie-admin logs     view the logs"
    info "  magpie-admin help     list every command"
    # It's in ~/.local/bin. A Linux login adds that to PATH once it exists
    # (a new terminal finds it); macOS's shells don't.
    case ":$PATH:" in
        *":$HOME/.local/bin:"*) ;;
        *)
            printf '\n'
            if [ "$(uname -s)" = Darwin ]; then
                info "Put magpie-admin on your PATH:"
                info "  echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.zshrc && exec zsh"
            else
                info "magpie-admin isn't on this terminal's PATH yet. Open a new terminal, or run:"
                info "  export PATH=\"\$HOME/.local/bin:\$PATH\""
            fi
            ;;
    esac
}

# Put `magpie-admin` on this user's PATH (a shim in ~/.local/bin).
install_shim() {
    _bin="$HOME/.local/bin"
    mkdir -p "$_bin"
    printf '#!/bin/sh\nexec sh '\''%s'\'' "$@"\n' "$HERE/magpie-admin.sh" > "$_bin/magpie-admin"
    chmod 700 "$_bin/magpie-admin"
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

# Every command here needs an install in this folder.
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
