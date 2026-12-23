#!/bin/sh
#
# magpie-admin: the self-hosted install's operator command. Run from the
# install's folder, or as `magpie-admin` once install has put it on your PATH:
#
#   status               what's running, the version and the address
#   versions             this install's version, and the releases newer than it
#   start | stop | restart
#                        start it (applying any change to .env), stop it (the
#                        data stays), or both
#   logs [service...]    follow the logs (all services, or the ones named:
#                        setup, core, cron, web, caddy, db, address)
#   settings             list the settings (secrets hidden)
#   set KEY=VALUE...     change settings, and apply them
#   unset KEY...         go back to a setting's default, and apply it
#   install [vX.Y.Z]     set up this folder (secrets, the LLM) and start it
#   upgrade [vX.Y.Z]     move to a release (the newest by default) and restart
#   backup [file]        dump the database (keep .env with it: it holds the key)
#   restore <file>       replace the database with a backup
#   import <checkout>    move a git-checkout install (the quickstart's) in here
#   password <email>     change an account's password
#   rotate-key           change the key that encrypts saved secrets
#
# It runs docker compose in this folder underneath (DEPLOY.md).
#
# POSIX sh (shellcheck -s sh in CI).
set -eu
# What this writes (.env, database dumps) is this user's alone.
umask 077

REPO_SLUG="obris-dev/openmagpie"
# Paths given on the command line are from where it was run.
CALLER_PWD="$(pwd)"
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

# The quickstart's env and LLM helpers, pointed at this folder's files.
OPENMAGPIE_ENV_FILE=.env
OPENMAGPIE_ENV_EXAMPLE_FILE=env.example
# A key change's pending key, in run/, which core and cron see (read-only)
# and refuse to start while it's there.
OPENMAGPIE_ROTATING_KEY_FILE=run/rotating-secrets-key
export OPENMAGPIE_ENV_FILE OPENMAGPIE_ENV_EXAMPLE_FILE OPENMAGPIE_ROTATING_KEY_FILE
# The seeded login of a git-checkout install (seed_quickstart's defaults).
SEEDED_EMAIL="local@openmagpie.local"
SEEDED_PASSWORD="openmagpie-local"
# The database a restore loads into first, swapped in only once it's whole.
RESTORE_DB="openmagpie_restore"
MANAGE="uv run --no-sync --package openmagpie-core python apps/core/manage.py"
# The same, for lib/'s helpers (stop_jobs) and the key change.
OPENMAGPIE_MANAGE_RUN="$MANAGE"
export OPENMAGPIE_MANAGE_RUN

if [ -t 1 ]; then
    BOLD=$(printf '\033[1m'); RED=$(printf '\033[0;31m'); GREEN=$(printf '\033[0;32m'); NC=$(printf '\033[0m')
else
    BOLD=''; RED=''; GREEN=''; NC=''
fi
info() { printf '%s\n' "  $1"; }
step() { printf '\n%s\n' "${BOLD}$1${NC}"; }
ok() { printf '%s\n' "  ${GREEN}+${NC} $1"; }
fail() { printf '\n%s\n\n' "  ${RED}x $1${NC}" >&2; exit 1; }
interactive() { [ -t 1 ] && [ -r /dev/tty ]; }

# What to clean up on the way out, whatever the way out.
EXIT_CLEANUP=""
on_exit() { EXIT_CLEANUP="$EXIT_CLEANUP $1;"; }
trap 'eval "$EXIT_CLEANUP"' EXIT
# Ctrl-C and a stop signal leave through the same way out (sh may skip the
# EXIT trap on a signal otherwise).
trap 'exit 130' INT
trap 'exit 143' TERM

# $1 as an absolute path, a relative one taken from where this was run.
from_caller() {
    case "$1" in /*) printf '%s' "$1" ;; *) printf '%s' "$CALLER_PWD/$1" ;; esac
}

# 0 when version $1 is older than $2 (both vX.Y.Z); 1 otherwise, or when
# either isn't a release version (a test build's tag). Equal isn't older.
# scripts/install.sh has the same check.
older_than() {
    printf '%s\n%s\n' "$1" "$2" | grep -Eqv '^v[0-9]+\.[0-9]+\.[0-9]+$' && return 1
    [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "${1#v}" "${2#v}" | sort -t. -k1,1n -k2,2n -k3,3n | head -n1)" = "${1#v}" ]
}

# This install's compose project (its containers and volumes are named for it).
project_name() {
    [ -z "${COMPOSE_PROJECT_NAME:-}" ] || { printf '%s' "$COMPOSE_PROJECT_NAME"; return; }
    sed -n 's/^name:[[:space:]]*//p' compose.yaml | head -n1
}

# ── Files and versions ──────────────────────────────────────────────────

# Repo file $3, at version $1, saved as $2/$4: downloaded from GitHub at
# that tag, or copied from a checkout when OPENMAGPIE_SOURCE is set.
fetch_file() {
    mkdir -p "$2/$(dirname "$4")" || return 1
    if [ -n "${OPENMAGPIE_SOURCE:-}" ]; then
        cp "$OPENMAGPIE_SOURCE/$3" "$2/$4"
    else
        curl -fsSL "https://raw.githubusercontent.com/$REPO_SLUG/$1/$3" -o "$2/$4"
    fi
}

# The files that make an install, for version $1, into folder $2: each from
# its place in the repo to its place in the install. .env and backups/ are
# the install's own and never among them. (Each stops on a failure itself:
# callers test this function, which turns off set -e inside it.)
fetch_bundle() {
    fetch_file "$1" "$2" selfhost/compose.yaml         compose.yaml    || return 1
    fetch_file "$1" "$2" selfhost/Caddyfile            Caddyfile       || return 1
    fetch_file "$1" "$2" selfhost/env.example          env.example     || return 1
    fetch_file "$1" "$2" selfhost/magpie-admin.sh      magpie-admin.sh || return 1
    fetch_file "$1" "$2" scripts/quickstart/_lib.sh    lib/_lib.sh     || return 1
    fetch_file "$1" "$2" scripts/quickstart/_engine.sh lib/_engine.sh  || return 1
    fetch_file "$1" "$2" scripts/rotate-secrets-key.sh lib/rotate-secrets-key.sh || return 1
}

# Version $1's install files, in a new folder beside this one's (its path
# printed), or nothing changed and a failure.
stage_bundle() {
    _stage="$(mktemp -d "$HERE/.fetch.XXXXXX")"
    fetch_bundle "$1" "$_stage" || { rm -rf "$_stage"; return 1; }
    printf '%s' "$_stage"
}

# Move a staged bundle ($1) into this folder. This script is one of its
# files: a rename replaces it without changing the file the shell is still
# reading. .env and backups/ aren't touched.
place_bundle() {
    (cd "$1" && find . -type f) | while IFS= read -r _f; do
        mkdir -p "$(dirname "$_f")" && mv "$1/$_f" "$_f" || exit 1
    done || fail "Couldn't move the install files into $HERE (permissions?)."
    rm -rf "$1"
}

# The stable releases, oldest first, one per line, or nothing: vX.Y.Z only
# (prereleases and the CLI's cli-v* tags left out), sorted by number.
stable_releases() {
    curl -fsSL "https://api.github.com/repos/$REPO_SLUG/releases?per_page=100" 2>/dev/null \
        | grep -oE '"tag_name"[[:space:]]*:[[:space:]]*"[^"]+"' \
        | sed -E 's/.*"([^"]+)"$/\1/' \
        | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' \
        | sed 's/^v//' | sort -t. -k1,1n -k2,2n -k3,3n | sed 's/^/v/' || true
}

# The newest stable release, or nothing (scripts/install.sh's
# resolve_version picks it the same way).
latest_release() {
    stable_releases | tail -n1
}

# 0 when release $1 is newer than this install's version $2. A prerelease
# (v0.20.0-alpha.2) is older than its own release (v0.20.0). A version that
# isn't a release (a test build's tag) can't be compared: 1.
newer_than() {
    case "$2" in
        v[0-9]*.[0-9]*.[0-9]*-*)
            _base="${2%%-*}"
            [ "$1" = "$_base" ] || older_than "$_base" "$1"
            ;;
        *) older_than "$2" "$1" ;;
    esac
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
    manage() {
        # shellcheck disable=SC2086  # MANAGE is the command, split on purpose
        docker compose exec -T core $MANAGE "$@"
    }

    # The LLM probe, from the core image (this folder has no checkout): it
    # reaches an LLM on this machine as host.docker.internal, as core will.
    engine_probe_run() {
        docker run --rm --add-host host.docker.internal:host-gateway -e ENGINE_PROBE_KEY -w /app/apps/core \
            --entrypoint uv "ghcr.io/obris-dev/openmagpie-core:${OPENMAGPIE_VERSION:-$(env_get OPENMAGPIE_VERSION .env)}" \
            run --no-sync --package openmagpie-core python -m engine.scripts.probe "$(engine_url_for_save "$1")"
    }
}

# ── What every command needs ────────────────────────────────────────────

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

# ── Ports ───────────────────────────────────────────────────────────────
# Caddy publishes an HTTP and an HTTPS port. Before it starts, they must be
# free, or already its own. A busy one stops it there, saying which and the
# two ways on (other ports, or stopping what has them). Nothing moves a
# port by itself.

# The HTTP and HTTPS ports configured (the environment over .env).
http_port() {
    _port="${OPENMAGPIE_HTTP_PORT:-$(env_get OPENMAGPIE_HTTP_PORT .env)}"
    printf '%s' "${_port:-80}"
}
https_port() {
    _port="${OPENMAGPIE_HTTPS_PORT:-$(env_get OPENMAGPIE_HTTPS_PORT .env)}"
    printf '%s' "${_port:-443}"
}

# 0 when $1 is a port number (1 to 65535, no leading zero).
valid_port() {
    case "$1" in "" | 0* | *[!0-9]*) return 1 ;; esac
    [ "$1" -ge 1 ] && [ "$1" -le 65535 ]
}

# The Caddy image this install runs, which the probe borrows.
caddy_image() {
    sed -n 's/^[[:space:]]*image:[[:space:]]*\(caddy:.*\)/\1/p' compose.yaml | head -n1
}

# 0 when host port $1 can be published, probed the way compose publishes it
# (every address, so a program holding it on one address counts). Any other
# refusal from Docker isn't a busy port: it stops, with what Docker said.
port_free() {
    _out="$(docker run --rm -p "$1:9" "$(caddy_image)" true 2>&1 >/dev/null)" && return 0
    case "$_out" in
        *"already in use"* | *"already allocated"* | *"address in use"*) return 1 ;;
    esac
    _said="$(printf '%s\n' "$_out" | grep -v -e '^[[:space:]]*$' -e 'Unable to find image' -e "Run 'docker run --help'" | head -n1)"
    fail "Couldn't check port $1: Docker said \"$_said\". Check Docker can run containers (docker run --rm hello-world), then run this again."
}

caddy_running() {
    [ -n "$(docker compose ps -q --status running caddy 2>/dev/null)" ]
}

# The host port this install's running Caddy publishes for its port $1 (80
# or 443), or nothing when it isn't running.
held_port() {
    docker compose port caddy "$1" 2>/dev/null | sed 's/.*://' | head -n1
}

# Host port $1 is the one this install's running Caddy has as its port $2.
held_by_us() {
    caddy_running && [ "$1" = "$(held_port "$2")" ]
}

# The host port in use for Caddy's port $1 (80 or 443): what it publishes
# while running, else the setting.
port_in_effect() {
    if caddy_running; then
        held_port "$1"
    elif [ "$1" = 80 ]; then
        http_port
    else
        https_port
    fi
}

# The command that shows which programs hold the ports given: ss on Linux,
# lsof on macOS (sudo for both: a root-owned listener is hidden otherwise).
who_holds() {
    if [ "$(uname -s)" = Darwin ]; then
        printf 'sudo lsof -nP -sTCP:LISTEN'
        for _p in "$@"; do printf ' -iTCP:%s' "$_p"; done
    else
        printf "sudo ss -ltnp | grep -E ':(%s) '" "$(printf '%s' "$*" | tr ' ' '|')"
    fi
}

# A domain gets its certificate and serves HTTPS on ports 80 and 443
# themselves: refused with others ($1 the address, $2 and $3 the ports).
domain_ports_ok() {
    case "$1" in "" | :*) return 0 ;; esac
    [ "$2" = 80 ] && [ "$3" = 443 ] && return 0
    fail "A domain needs ports 80 and 443 (for its certificate and HTTPS), not $2 and $3: magpie-admin unset OPENMAGPIE_HTTP_PORT OPENMAGPIE_HTTPS_PORT, and stop what has 80 and 443."
}

# Of HTTP port $1 and HTTPS port $2, the ones another program has.
busy_ports() {
    _busy=""
    if ! held_by_us "$1" 80 && ! port_free "$1"; then _busy="$1"; fi
    if ! held_by_us "$2" 443 && ! port_free "$2"; then _busy="${_busy:+$_busy }$2"; fi
    printf '%s' "$_busy"
}

# The settings that step around busy ports $3 (of HTTP $1 and HTTPS $2):
# 8080 and 8443, or 8081 and 9443 when those are the busy ones.
other_ports() {
    _other=""
    case " $3 " in *" $1 "*) [ "$1" = 8080 ] && _to=8081 || _to=8080; _other="OPENMAGPIE_HTTP_PORT=$_to" ;; esac
    case " $3 " in *" $2 "*) [ "$2" = 8443 ] && _to=9443 || _to=8443; _other="${_other:+$_other }OPENMAGPIE_HTTPS_PORT=$_to" ;; esac
    printf '%s' "$_other"
}

# How to apply settings $1: a setting on an install that has started (then
# the import, if one is under way), else the install run again with them.
how_to_apply() {
    if install_finished; then
        printf 'magpie-admin set %s%s' "$1" "${OPENMAGPIE_IMPORT_FROM:+, then magpie-admin import \"$OPENMAGPIE_IMPORT_FROM\"}"
    else
        printf '%s%s sh "%s/magpie-admin.sh" install %s' "$1" \
            "${OPENMAGPIE_IMPORT_FROM:+ OPENMAGPIE_IMPORT_FROM=\"$OPENMAGPIE_IMPORT_FROM\"}" "$HERE" "${OPENMAGPIE_VERSION:-}"
    fi
}

# Say busy ports $3 (of HTTP $1 and HTTPS $2) are taken, and the ways on.
say_busy() {
    case "$3" in
        *" "*) _ports="Ports ${3% *} and ${3#* } are"; _them=them ;;
        *) _ports="Port $3 is"; _them=it ;;
    esac
    # shellcheck disable=SC2086  # $3 is a list of ports, split on purpose
    _see="$(who_holds $3)"
    printf '\n' >&2
    printf '%s\n' "  ${RED}x $_ports in use on this machine, by another program.${NC}" \
        "    To use other ports instead: $(how_to_apply "$(other_ports "$1" "$2" "$3")")" \
        "    Or stop what has $_them. To see what: $_see" >&2
    printf '\n' >&2
}

# Before Caddy starts: its ports free (or its own), or stop here.
check_ports() {
    _http="$(http_port)"
    _https="$(https_port)"
    [ "$_http" != "$_https" ] || fail "HTTP and HTTPS can't share port $_http: give HTTPS another (OPENMAGPIE_HTTPS_PORT)."
    domain_ports_ok "$(env_get OPENMAGPIE_ADDRESS .env)" "$_http" "$_https"
    _busy="$(busy_ports "$_http" "$_https")" || exit 1
    [ -n "$_busy" ] || return 0
    say_busy "$_http" "$_https" "$_busy"
    exit 1
}

# ── Everything else every command needs ────────────────────────────────

# A key change that didn't finish: core would start on the wrong key.
not_rotating() {
    [ ! -f "$ROTATING_KEY_FILE" ] \
        || fail "A change of the encryption key didn't finish, so OpenMagpie can't start yet. Finish it: magpie-admin rotate-key"
}

# Remove setting $1 from .env (the default applies): written aside and
# moved in, owner-only, as env_set does.
env_unset() {
    if { grep -v "^$1=" .env || [ $? -eq 1 ]; } > ".env.tmp.$$" && chmod 600 ".env.tmp.$$" && mv ".env.tmp.$$" .env; then
        return 0
    fi
    rm -f ".env.tmp.$$"
    return 1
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

# A fresh .env: the example, the version, and secrets of its own. Refused
# when an earlier install's database is still here: its password and key
# are in that install's .env, and these new ones couldn't open it.
write_env() {
    _volume="$(project_name)_pgdata"
    if docker volume inspect "$_volume" >/dev/null 2>&1; then
        fail "A database from an earlier install is still here (the $_volume volume): put that install's .env in $HERE and run this again, or delete it with docker volume rm $_volume."
    fi
    cp env.example .env
    chmod 600 .env
    if ! _pg="$(new_key 24)"; then fail "$KEY_GENERATION_FAILED"; fi
    fresh_local_secrets .env || exit 1
    env_set POSTGRES_PASSWORD "$(printf '%s' "$_pg" | tr -d '=')" .env || fail "Couldn't write .env."
    if [ -n "${DO_NOT_TRACK:-}" ]; then env_set DO_NOT_TRACK "$DO_NOT_TRACK" .env || fail "Couldn't write .env."; fi
}

psql_admin() {
    docker compose exec -T db psql -q -v ON_ERROR_STOP=1 -U openmagpie -d postgres "$@"
}

# Applied migrations in database $1 that this version doesn't have: a
# number, or nothing when it couldn't be read. Older installs' migrations
# that were since squashed sit below each app's newest, so only ones past
# it count.
newer_migrations() {
    # shellcheck disable=SC2086  # MANAGE is the command, split on purpose
    docker compose run --rm --no-deps -T -e POSTGRES_DB="$1" core $MANAGE shell -c "
from django.db import connection
from django.db.migrations.loader import MigrationLoader
loader = MigrationLoader(connection)
top = {}
for app, name in loader.disk_migrations:
    if name[:4].isdigit():
        top[app] = max(top.get(app, 0), int(name[:4]))
print(sum(1 for app, name in loader.applied_migrations if app in top and name[:4].isdigit() and int(name[:4]) > top[app]))
" 2>/dev/null | tail -n1
}

# Replace the database with the dump in file $1 (nothing else of this
# install's running). It loads into a database of its own first and is
# swapped in only once it loaded whole and isn't from a newer version, so a
# failure leaves the database as it was. $2 says how to get back. Owners and
# grants aren't carried: this install's own user owns everything.
restore_dump() {
    docker compose up -d --wait db || fail "The database didn't start: magpie-admin logs db says why."
    psql_admin -c "DROP DATABASE IF EXISTS $RESTORE_DB WITH (FORCE)" -c "CREATE DATABASE $RESTORE_DB OWNER openmagpie" \
        || fail "Couldn't make a database to load $1 into. $2"
    if ! docker compose exec -T db pg_restore -U openmagpie -d "$RESTORE_DB" --no-owner --no-acl --exit-on-error < "$1"; then
        psql_admin -c "DROP DATABASE IF EXISTS $RESTORE_DB WITH (FORCE)" >/dev/null 2>&1 || true
        fail "Couldn't load $1 (a backup of OpenMagpie's database, from Postgres 16 or older?): the database is as it was. $2"
    fi
    case "$(newer_migrations "$RESTORE_DB")" in
        0) ;;
        "" | *[!0-9]*)
            psql_admin -c "DROP DATABASE IF EXISTS $RESTORE_DB WITH (FORCE)" >/dev/null 2>&1 || true
            fail "Couldn't check which version $1 is from (magpie-admin logs core): the database is as it was. $2"
            ;;
        *)
            psql_admin -c "DROP DATABASE IF EXISTS $RESTORE_DB WITH (FORCE)" >/dev/null 2>&1 || true
            fail "$1 is from a newer OpenMagpie than this install runs ($(env_get OPENMAGPIE_VERSION .env)): upgrade this install to that version first (magpie-admin upgrade). The database is as it was. $2"
            ;;
    esac
    psql_admin \
        -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'openmagpie' AND pid <> pg_backend_pid()" \
        -c "DROP DATABASE IF EXISTS openmagpie_previous" \
        -c "ALTER DATABASE openmagpie RENAME TO openmagpie_previous" \
        -c "ALTER DATABASE $RESTORE_DB RENAME TO openmagpie" \
        -c "DROP DATABASE openmagpie_previous WITH (FORCE)" >/dev/null \
        || fail "Couldn't swap the loaded database in (magpie-admin logs db). $2"
}

# Start core and cron on the restored database (setup migrates it first),
# make sure the quickstart's well-known login isn't on the network as it
# was, then start the rest. $1, if given, says how to get back.
start_restored() {
    docker compose up -d --wait --force-recreate core cron || fail "It didn't start: magpie-admin logs setup core says why. ${1:-}"
    _seeded="$(manage shell -c "from accounts.models.user import User; u = User.objects.filter(email='$SEEDED_EMAIL').first(); print(int(bool(u and u.check_password('$SEEDED_PASSWORD'))))" | tail -n1)"
    _change="magpie-admin password $SEEDED_EMAIL, then magpie-admin start"
    case "$_seeded" in
        0) ;;
        1)
            interactive || fail "$SEEDED_EMAIL still has the quickstart's password, so the web app isn't started. Change it: $_change."
            info "$SEEDED_EMAIL still has the quickstart's well-known password, and this install is on your network: choose a new one."
            # shellcheck disable=SC2086  # MANAGE is the command, split on purpose
            docker compose exec core $MANAGE changepassword "$SEEDED_EMAIL" < /dev/tty \
                || fail "The password wasn't changed, so the web app isn't started. Change it: $_change."
            ;;
        *) fail "Couldn't check for the quickstart's login, so the web app isn't started: magpie-admin logs core says why, then magpie-admin start." ;;
    esac
    check_ports
    docker compose up -d --wait || fail "It didn't start: magpie-admin logs web caddy says why."
}

# One command at a time changes this install: an exclusive lock on
# run/admin.lock, held for the whole run and let go of by the kernel if it
# dies (an upgrade's hand-off keeps it). Without flock (macOS), a lock
# folder holding the command's process ID stands in, taken back from a
# process that's gone.
take_lock() {
    mkdir -p run
    _busy_msg="Another magpie-admin command is changing this install: let it finish, then run this again."
    if command -v flock >/dev/null 2>&1; then
        exec 8>run/admin.lock
        flock -n 8 || fail "$_busy_msg"
        return 0
    fi
    _lockdir=run/admin.lock.d
    if ! mkdir "$_lockdir" 2>/dev/null; then
        _holder="$(cat "$_lockdir/pid" 2>/dev/null || true)"
        if [ -n "$_holder" ] && [ "$_holder" != "$$" ] && kill -0 "$_holder" 2>/dev/null; then
            fail "Another magpie-admin command is changing this install (process $_holder): let it finish, then run this again. If nothing is running, remove $HERE/$_lockdir and run this again."
        fi
        rm -rf "$_lockdir"
        mkdir "$_lockdir" 2>/dev/null || fail "$_busy_msg"
    fi
    printf '%s\n' "$$" > "$_lockdir/pid"
    on_exit "rm -rf '$HERE/$_lockdir'"
}

# ── Commands ────────────────────────────────────────────────────────────

cmd_install() {
    require_docker
    load_lib
    _version="${1:-${OPENMAGPIE_VERSION:-}}"
    # A .env with its key was finished (a database may use its secrets):
    # kept. One without was cut short before anything used it: written anew.
    if [ -f .env ] && [ -n "$(env_get SECRETS_ENCRYPTION_KEY .env)" ]; then
        info "Keeping the existing .env (its secrets and settings)."
    else
        write_env
        ok "Wrote .env with this install's own secrets (keep it with your backups)"
    fi
    [ ! -f .env ] || not_rotating
    # Ports named for the install (to step around ones in use) are kept.
    for _p in "${OPENMAGPIE_HTTP_PORT:-}" "${OPENMAGPIE_HTTPS_PORT:-}"; do
        [ -z "$_p" ] || valid_port "$_p" || fail "$_p isn't a port number (1 to 65535)."
    done
    if [ -n "${OPENMAGPIE_HTTP_PORT:-}" ]; then env_set OPENMAGPIE_HTTP_PORT "$OPENMAGPIE_HTTP_PORT" .env || fail "Couldn't write .env."; fi
    if [ -n "${OPENMAGPIE_HTTPS_PORT:-}" ]; then env_set OPENMAGPIE_HTTPS_PORT "$OPENMAGPIE_HTTPS_PORT" .env || fail "Couldn't write .env."; fi
    if [ -z "$_version" ]; then _version="$(env_get OPENMAGPIE_VERSION .env)"; fi
    if [ -z "$_version" ]; then _version="$(latest_release)"; fi
    [ -n "$_version" ] || fail "Couldn't look up the newest release (no network, or GitHub's rate limit). Name one from https://github.com/$REPO_SLUG/releases: magpie-admin install vX.Y.Z"
    # The version goes in .env once the install has started (below): until
    # then it's only in this run's environment (which compose reads over
    # .env), so an install stopped before it started is picked up again as
    # an install, not taken for a finished one.
    OPENMAGPIE_VERSION="$_version"
    export OPENMAGPIE_VERSION

    step "Getting OpenMagpie $_version"
    get_images "$_version" compose.yaml \
        || fail "No OpenMagpie images for $_version (is it a release from 0.20.0 on, and can this machine reach ghcr.io?)."

    if [ -n "${OPENMAGPIE_IMPORT_FROM:-}" ]; then
        # The import brings the old install's LLM; nothing listens on the
        # network until it's in. Its ports are checked before anything
        # starts, so a busy one is fixed by running this install again.
        check_ports
        docker compose up -d --wait core || fail "It didn't start: magpie-admin logs setup core says why."
        env_set OPENMAGPIE_VERSION "$_version" .env || fail "Couldn't write .env."
        install_shim
        cmd_import "$OPENMAGPIE_IMPORT_FROM"
        return
    fi
    configure_engine
    step "Starting it"
    check_ports
    docker compose up -d --wait || fail "It didn't start: magpie-admin logs setup core web caddy says why."
    env_set OPENMAGPIE_VERSION "$_version" .env || fail "Couldn't write .env."
    install_shim
    printf '\n%s\n' "OpenMagpie collects ANONYMOUS usage telemetry (no content, no personal data). Turn it off: magpie-admin set DO_NOT_TRACK=1"
    where_to_go new
}

cmd_upgrade() {
    require_docker
    load_lib
    [ -f .env ] || fail "No .env here: run magpie-admin install first."
    not_rotating
    _from="$(env_get OPENMAGPIE_VERSION .env)"
    _to="${1:-$(latest_release)}"
    [ -n "$_to" ] || fail "Couldn't look up the newest release (no network, or GitHub's rate limit). Name one from https://github.com/$REPO_SLUG/releases: magpie-admin upgrade vX.Y.Z"
    if older_than "$_to" "$_from"; then
        fail "$_to is older than this install ($_from): its database can't go back. Restore a backup taken on $_to instead."
    fi
    step "Upgrading $_from -> $_to"
    _stage="$(stage_bundle "$_to")" || fail "Couldn't get $_to's install files (is it a release from 0.20.0 on?): nothing changed."
    if ! get_images "$_to" "$_stage/compose.yaml"; then
        rm -rf "$_stage"
        fail "Couldn't get $_to's images (can this machine reach ghcr.io?): nothing changed."
    fi
    # Migrations only go forward: keep a way back.
    docker compose up -d --wait db >/dev/null 2>&1 || true
    cmd_backup "$(backup_name before-upgrade)"
    place_bundle "$_stage"
    # The new version's own script finishes, so it starts what it ships
    # the way it knows how.
    exec sh "$HERE/magpie-admin.sh" finish-upgrade "$_to"
}

# An upgrade's last part, in the version upgraded to: the passes running
# now finish and let go of their locks, then it starts at $1.
cmd_finish_upgrade() {
    require_docker
    load_lib
    stop_jobs core cron || true
    env_set OPENMAGPIE_VERSION "$1" .env || fail "Couldn't write .env."
    check_ports
    docker compose up -d --wait --remove-orphans || fail "It didn't start: magpie-admin logs setup core web caddy says why."
    ok "Upgraded to $1 (setup applied any new migrations)"
    where_to_go existing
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
    [ -n "${1:-}" ] || fail "Name the checkout, e.g. magpie-admin import ~/openmagpie"
    _old="$(cd "$(from_caller "$1")" 2>/dev/null && pwd)" || fail "$1 isn't a folder."
    if [ ! -f "$_old/docker-compose.yml" ] || [ ! -f "$_old/apps/core/.env" ]; then
        fail "$_old isn't an OpenMagpie checkout with a .env (apps/core/.env)."
    fi
    [ -f .env ] || fail "Install this folder first: magpie-admin install."
    not_rotating
    _old_project="$(cd "$_old" && docker compose config 2>/dev/null | sed -n 's/^name:[[:space:]]*//p' | head -n1)"
    [ "$_old_project" != "$(project_name)" ] \
        || fail "$_old and this install are both the compose project $_old_project: set COMPOSE_PROJECT_NAME in one of them first."
    # The old settings as compose reads them (no CRs, no leading space or
    # `export `), for both the checks and the carry below.
    _old_env="$HERE/.import-env.$$"
    tr -d '\r' < "$_old/apps/core/.env" | sed -e 's/^[[:space:]]*//' -e 's/^export[[:space:]][[:space:]]*//' > "$_old_env"
    on_exit "rm -f '$_old_env'"
    # The example key is public: an install on the network can't keep it.
    _old_key="$(env_get SECRETS_ENCRYPTION_KEY "$_old_env")"
    _example_key="$(tr -d '\r' < "$_old/apps/core/.env.example" 2>/dev/null | grep '^SECRETS_ENCRYPTION_KEY=' | tail -n1 | cut -d= -f2-)"
    if [ -n "$_old_key" ] && [ "$_old_key" = "$_example_key" ]; then
        fail "$_old still uses the example encryption key: run make rotate-secrets-key in it first, then import it."
    fi
    docker compose up -d --wait core || fail "It didn't start: magpie-admin logs setup core says why."
    case "$(manage shell -c 'from accounts.models.user import User; print(int(User.objects.exists()))' | tail -n1)" in
        0) ;;
        1) fail "This install already has accounts: import only into a fresh install." ;;
        *) fail "Couldn't read this install's accounts: magpie-admin logs core says why." ;;
    esac
    # Before the checkout is stopped: the end of the import starts the web.
    OPENMAGPIE_IMPORT_FROM="$_old"
    check_ports

    _back="The old install is stopped, its data untouched: make up && make up-jobs in $_old bring it back."
    step "Stopping the old install's work"
    # The checkout runs its own manage.py (the default), not this install's.
    (cd "$_old" && OPENMAGPIE_MANAGE_RUN="uv run --package openmagpie-core python apps/core/manage.py" && stop_jobs core) >/dev/null 2>&1 || true
    if [ -f "$_old/Makefile" ]; then (cd "$_old" && make down-jobs) >/dev/null 2>&1 || true; fi
    (cd "$_old" && docker compose stop web core) >/dev/null 2>&1 || true
    (cd "$_old" && docker compose up -d --wait db) || fail "Couldn't start the old install's database. $_back"

    step "Copying its database"
    mkdir -p backups
    _dump="backups/import-$(date +%Y%m%d-%H%M%S).dump"
    if ! (cd "$_old" && docker compose exec -T db pg_dump -U openmagpie -Fc --no-owner --no-acl openmagpie) > "$_dump" \
        || [ ! -s "$_dump" ]; then
        rm -f "$_dump"
        fail "Couldn't dump the old database; nothing here changed. $_back"
    fi
    ok "Dumped to $_dump"
    # Not needed past here: stopped now, its volume kept for a way back.
    (cd "$_old" && docker compose stop db) >/dev/null 2>&1 || true

    step "Loading it here"
    stop_jobs core cron || true
    docker compose stop caddy web cron core
    restore_dump "$_dump" "$_back To try again: magpie-admin import $_old."

    step "Carrying its settings"
    # Everything but what this install decides itself (its environment,
    # secret key, database, addresses, cookies), so the encryption key, the
    # LLM and any tuning come along.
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
    ok "Carried its encryption key, LLM and settings"

    start_restored "$_back"
    ok "Imported. $_back"
    where_to_go existing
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

# ── Running it ──────────────────────────────────────────────────────────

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

# This install's version, and the stable releases newer than it. Never the
# prereleases: those are for whoever names one (the releases page lists them).
cmd_versions() {
    require_install
    _current="$(env_get OPENMAGPIE_VERSION .env)"
    _releases="$(stable_releases)"
    _newest="$(printf '%s\n' "$_releases" | tail -n1)"
    printf '\n  %-14s %s\n' "this install" "${_current:-unknown}"
    if [ -z "$_newest" ]; then
        printf '  %-14s %s\n' "newest" "couldn't look it up (no network, or GitHub's rate limit)"
    else
        _newer="$(printf '%s\n' "$_releases" | while IFS= read -r _v; do
            if [ -n "$_v" ] && newer_than "$_v" "$_current"; then printf '%s ' "$_v"; fi
        done)"
        if [ -n "$_newer" ]; then
            printf '  %-14s %s\n' "newest" "$_newest     upgrade with: magpie-admin upgrade"
            printf '  %-14s %s\n' "newer" "$_newer"
        elif [ "$_current" = "$_newest" ]; then
            printf '  %-14s %s\n' "newest" "$_newest     this install is on the newest release"
        elif printf '%s' "$_current" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+'; then
            # A release, none newer, not the newest: ahead of it (a prerelease
            # of what comes next).
            printf '  %-14s %s\n' "newest" "$_newest     this install is ahead of it"
        else
            printf '  %-14s %s\n' "newest" "$_newest"
        fi
    fi
    printf '  %-14s %s\n\n' "all releases" "https://github.com/$REPO_SLUG/releases"
}

# A setting holds a secret when its name says so.
is_secret() {
    case "$1" in *KEY* | *SECRET* | *PASSWORD* | *TOKEN*) return 0 ;; *) return 1 ;; esac
}

# The settings in .env, secrets hidden.
cmd_settings() {
    require_install
    grep -E '^[A-Za-z_][A-Za-z0-9_]*=' .env | while IFS= read -r _line; do
        _key="${_line%%=*}"
        _value="${_line#*=}"
        if [ -n "$_value" ] && is_secret "$_key"; then _value="****"; fi
        printf '  %s=%s\n' "$_key" "$_value"
    done
    info ""
    info "Change one: magpie-admin set KEY=VALUE (DEPLOY.md describes each)."
}

# Settings this command doesn't change: other commands own them.
refuse_owned() {
    case "$1" in
        OPENMAGPIE_VERSION) fail "OPENMAGPIE_VERSION changes with an upgrade: magpie-admin upgrade [vX.Y.Z]" ;;
        SECRETS_ENCRYPTION_KEY | SECRETS_NEW_ENCRYPTION_KEY)
            fail "$1 changes only with magpie-admin rotate-key: a new key can't open what the old one sealed." ;;
        POSTGRES_PASSWORD) fail "POSTGRES_PASSWORD stays as it is: the database keeps the one it was made with." ;;
        COMPOSE_PROJECT_NAME | COMPOSE_FILE)
            fail "$1 stays as it is: this install's data lives under its own compose project and file." ;;
    esac
}

# A setting's name: letters, digits and _, not starting with a digit.
valid_name() {
    case "$1" in "" | [0-9]* | *[!A-Za-z0-9_]*) fail "$1 isn't a setting name (letters, digits and _)." ;; esac
}

# A value .env holds as given: compose reads $ as a variable, " #" as a
# comment, quotes and edge spaces its own way, and a new line as another
# setting. Refused, naming the character.
valid_value() {
    _nl="$(printf '\nx')"
    _nl="${_nl%x}"
    _cr="$(printf '\r')"
    _tab="$(printf '\t')"
    case "$2" in
        *"$_nl"* | *"$_cr"*) fail "$1's value has a line break: give it on one line." ;;
        *"$_tab#"*) fail "$1's value has a tab before a #, which compose would read as the start of a comment." ;;
        "$_tab"* | *"$_tab") fail "$1's value starts or ends with a tab: leave it out." ;;
        *'$'*) fail "$1's value has a \$, which compose would read as a variable. If it really has one, put it in .env by hand, written \$\$." ;;
        *" #"*) fail "$1's value has \" #\", which compose would read as the start of a comment." ;;
        \"* | \'* | *\" | *\') fail "$1's value starts or ends with a quote, which compose would take off: leave the quotes out." ;;
        " "* | *" ") fail "$1's value starts or ends with a space: leave it out." ;;
    esac
}


cmd_set() {
    require_started
    not_rotating
    [ $# -gt 0 ] || fail "Name a setting: magpie-admin set KEY=VALUE"
    # The address and ports after this change, checked as a whole.
    _new_http="$(http_port)"
    _new_https="$(https_port)"
    _new_address="$(env_get OPENMAGPIE_ADDRESS .env)"
    # All checked before any is written.
    for _pair in "$@"; do
        case "$_pair" in *=*) ;; *) fail "$_pair isn't KEY=VALUE: magpie-admin set KEY=VALUE" ;; esac
        _key="${_pair%%=*}"
        _value="${_pair#*=}"
        valid_name "$_key"
        refuse_owned "$_key"
        valid_value "$_key" "$_value"
        [ "$_key" != OPENMAGPIE_ADDRESS ] || _new_address="$_value"
        case "$_key" in
            OPENMAGPIE_HTTP_PORT | OPENMAGPIE_HTTPS_PORT)
                valid_port "$_value" || fail "$_key is a port number (1 to 65535)."
                if [ "$_key" = OPENMAGPIE_HTTP_PORT ]; then
                    _in_use="$(port_in_effect 80)"; _other="$(port_in_effect 443)"; _new_http="$_value"
                else
                    _in_use="$(port_in_effect 443)"; _other="$(port_in_effect 80)"; _new_https="$_value"
                fi
                [ "$_value" != "$_other" ] || fail "HTTP and HTTPS can't share port $_value: pick another."
                # The port this install uses already is its own; another
                # one has to be free.
                if [ "$_value" != "$_in_use" ] && ! port_free "$_value"; then
                    fail "Port $_value is in use on this machine: pick another. To see what has it: $(who_holds "$_value")"
                fi
                ;;
        esac
        if ! grep -q "^$_key=" .env && ! grep -Eq "^#? *$_key=" env.example; then
            info "$_key isn't in env.example (DEPLOY.md lists the settings); setting it anyway."
        fi
    done
    [ "$_new_http" != "$_new_https" ] || fail "HTTP and HTTPS can't share port $_new_http: pick another for one of them."
    domain_ports_ok "$_new_address" "$_new_http" "$_new_https"
    for _pair in "$@"; do
        env_set "${_pair%%=*}" "${_pair#*=}" .env || fail "Couldn't write .env."
        ok "Set ${_pair%%=*}"
    done
    # A setting changes core and cron: their running passes finish first.
    stop_jobs core cron || true
    cmd_start
}

cmd_unset() {
    require_started
    not_rotating
    [ $# -gt 0 ] || fail "Name a setting: magpie-admin unset KEY"
    for _key in "$@"; do
        valid_name "$_key"
        refuse_owned "$_key"
        grep -q "^$_key=" .env || fail "$_key isn't set here."
    done
    for _key in "$@"; do
        # A port going back to its default has to be free first.
        case "$_key" in
            OPENMAGPIE_HTTP_PORT) _default=80; _ours=80 ;;
            OPENMAGPIE_HTTPS_PORT) _default=443; _ours=443 ;;
            *) _default="" ;;
        esac
        if [ -n "$_default" ] && ! held_by_us "$_default" "$_ours" && ! port_free "$_default"; then
            fail "Port $_default is in use on this machine, so $_key stays as it is. To see what has it: $(who_holds "$_default")"
        fi
    done
    for _key in "$@"; do
        env_unset "$_key" || fail "Couldn't write .env."
        ok "Unset $_key (its default applies)"
    done
    stop_jobs core cron || true
    cmd_start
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

# Change the encryption key: the checkout's make rotate-secrets-key, run
# with this install's settings (cut-off-safe; run it again to finish).
cmd_rotate_key() {
    require_started
    [ -f lib/rotate-secrets-key.sh ] || fail "This install predates rotate-key: magpie-admin upgrade first."
    # Everything stops for a key change, its running passes asked to finish
    # first; the database stays up for it. The re-encrypting runs in a
    # one-off container of its own, and start brings it all back after.
    info "Stopping OpenMagpie for the key change (passes still running are asked to finish first)..."
    stop_jobs core cron || true
    for _svc in $(docker compose ps --services --status running 2>/dev/null); do
        [ "$_svc" = db ] || docker compose stop "$_svc" >/dev/null 2>&1 || true
    done
    ROTATE_LIB_DIR=./lib ROTATE_SERVICES="core cron" \
        ROTATE_AGAIN="magpie-admin rotate-key" ROTATE_LOGS="magpie-admin logs core" \
        ROTATE_NO_KEY="This install's .env is incomplete: restore it from your backups." \
        ROTATE_CONTAINER="$(project_name)-rotate-secrets" \
        sh ./lib/rotate-secrets-key.sh || exit 1
    cmd_start
}

# The header above, up to the notes for developers.
usage() {
    sed -n '3,/^# POSIX sh/p' "$HERE/magpie-admin.sh" | sed '$d' | sed 's/^# \{0,1\}//'
}

main() {
    _cmd="${1:-}"
    [ $# -gt 0 ] && shift
    # The commands that change the install take its lock; the ones that
    # only read it don't.
    case "$_cmd" in
        install | fetch | upgrade | finish-upgrade | start | stop | restart | set | unset | rotate-key | backup | restore | import)
            take_lock ;;
    esac
    case "$_cmd" in
        install) cmd_install "$@" ;;
        fetch)
            _stage="$(stage_bundle "${1:?name the version to fetch}")" || fail "Couldn't get $1's install files (is it a release from 0.20.0 on?)."
            place_bundle "$_stage"
            ;;
        upgrade) cmd_upgrade "$@" ;;
        finish-upgrade) cmd_finish_upgrade "$@" ;;
        status) cmd_status ;;
        versions) cmd_versions ;;
        start) cmd_start ;;
        stop) cmd_stop ;;
        restart) cmd_restart ;;
        settings) cmd_settings ;;
        set) cmd_set "$@" ;;
        unset) cmd_unset "$@" ;;
        password) cmd_password "$@" ;;
        rotate-key) cmd_rotate_key ;;
        logs) cmd_logs "$@" ;;
        backup) cmd_backup "$@" ;;
        restore) cmd_restore "$@" ;;
        import) cmd_import "$@" ;;
        "" | help | -h | --help) usage ;;
        *) usage; fail "Unknown command: $_cmd" ;;
    esac
}

main "$@"
