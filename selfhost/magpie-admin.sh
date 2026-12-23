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
# This file holds what has to work before the rest is here: fetching the
# install files (files.txt lists them), the lock, and the commands' list.
# The commands themselves are in lib/, by topic: run.sh (start, stop,
# status, logs, password), settings.sh, ports.sh, versions.sh, lifecycle.sh
# (install, upgrade), data.sh (backup, restore, import) and keys.sh
# (rotate-key).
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

# ── Files ──────────────────────────────────────────────────────────────────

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

# The files that make an install, for version $1, into folder $2: that
# version's files.txt first, then each file it names, from its place in the
# repo to its place in the install. .env and backups/ are the install's own
# and never among them. (Each stops on a failure itself: callers test this
# function, which turns off set -e inside it.)
fetch_bundle() {
    fetch_file "$1" "$2" selfhost/files.txt files.txt || return 1
    while read -r _from _to; do
        case "$_from" in '' | '#'*) continue ;; esac
        [ "$_to" = files.txt ] || fetch_file "$1" "$2" "$_from" "$_to" || return 1
    done < "$2/files.txt"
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

# The version this folder runs, for getting its files: the one being
# installed or upgraded to ($1, when given), else the one in .env.
own_version() {
    if [ -n "${1:-}" ]; then printf '%s' "$1"; return; fi
    sed -n 's/^OPENMAGPIE_VERSION=//p' .env 2>/dev/null | tail -n1
}

# Install files this folder is missing, got for version $1 before anything
# runs. An install upgraded by an older magpie-admin has only the files that
# one knew of (it had no files.txt): the rest come now.
ensure_files() {
    _have_all=1
    [ -f files.txt ] || _have_all=0
    if [ "$_have_all" = 1 ]; then
        while read -r _from _to; do
            case "$_from" in '' | '#'*) continue ;; esac
            [ -f "$_to" ] || { _have_all=0; break; }
        done < files.txt
    fi
    [ "$_have_all" = 0 ] || return 0
    if [ ! -f .env ] && [ -z "$1" ]; then
        fail "This folder isn't an OpenMagpie install. Install one: curl -fsSL https://openmagpie.ai | sh"
    fi
    [ -n "$1" ] || fail "This install is missing some of its files, and its .env doesn't say which version it runs. Run its install again: curl -fsSL https://openmagpie.ai | sh"
    take_lock
    _stage="$(mktemp -d "$HERE/.fetch.XXXXXX")"
    fetch_file "$1" "$_stage" selfhost/files.txt files.txt \
        || { rm -rf "$_stage"; fail "This install is missing files.txt and couldn't download it for $1. Check the network, then run this again."; }
    while read -r _from _to; do
        case "$_from" in '' | '#'*) continue ;; esac
        [ "$_to" = files.txt ] || [ -f "$_to" ] || fetch_file "$1" "$_stage" "$_from" "$_to" \
            || { rm -rf "$_stage"; fail "This install is missing $_to and couldn't download it for $1. Check the network, then run this again."; }
    done < "$_stage/files.txt"
    place_bundle "$_stage"
}

# The commands, by topic (files.txt brings them; ensure_files fills gaps).
# The paths are the repo's for shellcheck, which follows them (-x).
load_commands() {
    # shellcheck source=selfhost/lib/versions.sh
    . ./lib/versions.sh
    # shellcheck source=selfhost/lib/ports.sh
    . ./lib/ports.sh
    # shellcheck source=selfhost/lib/settings.sh
    . ./lib/settings.sh
    # shellcheck source=selfhost/lib/run.sh
    . ./lib/run.sh
    # shellcheck source=selfhost/lib/lifecycle.sh
    . ./lib/lifecycle.sh
    # shellcheck source=selfhost/lib/data.sh
    . ./lib/data.sh
    # shellcheck source=selfhost/lib/keys.sh
    . ./lib/keys.sh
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
    # Every command but fetch and help needs the rest of the install files.
    case "$_cmd" in
        fetch | "" | help | -h | --help) ;;
        install) ensure_files "$(own_version "${1:-${OPENMAGPIE_VERSION:-}}")"; load_commands ;;
        upgrade | finish-upgrade) ensure_files "$(own_version "${1:-}")"; load_commands ;;
        *) ensure_files "$(own_version)"; load_commands ;;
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
