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
# POSIX sh (shellcheck -s sh in pre-commit + CI).
#
# This file holds what has to work before the rest is here: getting the
# install files (files.txt lists them), the lock, and the list of commands.
# The commands are in lib/, by topic: run.sh (start, stop, restart, status,
# logs, password), settings.sh (settings, set, unset), versions.sh
# (versions), lifecycle.sh (install, upgrade), data.sh (backup, restore,
# import), keys.sh (rotate-key), and ports.sh (the port check).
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
# The same, for lib/_lib.sh's stop_jobs and the key change.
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

# 0 when a files.txt line's repo path ($1) and install path ($2) stay inside
# the repo and this folder, and off what's the install's own.
safe_entry() {
    [ -n "$2" ] || return 1
    case "/$1/" in //* | */../*) return 1 ;; esac
    case "/$2/" in //* | */../*) return 1 ;; esac
    case "$2" in .env | run/* | backups/* | .fetch.*) return 1 ;; esac
}

# File list $1's "repo-path install-path" lines, one per line: comments and
# blank lines left out, columns after the second ignored (a later release
# may add some). A line it can't use is printed to stderr, and it fails.
listed_files() {
    _lf_out=""
    while read -r _lf_from _lf_to _lf_rest || [ -n "$_lf_from" ]; do
        case "$_lf_from" in '' | '#'*) continue ;; esac
        if ! safe_entry "$_lf_from" "${_lf_to:-}"; then
            printf '  %s\n' "files.txt line this can't use: $_lf_from ${_lf_to:-}" >&2
            return 1
        fi
        _lf_out="$_lf_out$_lf_from $_lf_to
"
    done < "$1"
    printf '%s' "$_lf_out"
}

# The files that make an install, for version $1, into folder $2: that
# version's files.txt first, then each file it lists (only the ones this
# folder lacks, when $3 is "missing"). .env and backups/ are the install's
# own and never among them. (Each stops on a failure itself: callers test
# this function, which turns off set -e inside it.)
fetch_bundle() {
    fetch_file "$1" "$2" selfhost/files.txt files.txt || return 1
    _fb_list="$(listed_files "$2/files.txt")" || return 1
    while read -r _fb_from _fb_to; do
        if [ -z "$_fb_from" ] || [ "$_fb_to" = files.txt ]; then continue; fi
        if [ "${3:-}" = missing ] && [ -f "$HERE/$_fb_to" ]; then continue; fi
        fetch_file "$1" "$2" "$_fb_from" "$_fb_to" || return 1
    done <<EOF
$_fb_list
EOF
}

# Version $1's install files (or only the missing ones, $2), in a new folder
# beside this one's (its path printed), or nothing changed and a failure.
stage_bundle() {
    _stage="$(mktemp -d "$HERE/.fetch.XXXXXX")" || return 1
    fetch_bundle "$1" "$_stage" "${2:-}" || { rm -rf "$_stage"; return 1; }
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
# dies. An upgrade's hand-off keeps it: the new script finds the lock's file
# already open (fd 8) and holds on. Without flock (macOS), a lock folder
# holding the command's process ID stands in, taken back from a process
# that's gone (the hand-off keeps the same process ID). Taking it again in
# the same run does nothing.
ADMIN_LOCKED=0
take_lock() {
    [ "$ADMIN_LOCKED" = 0 ] || return 0
    mkdir -p run
    _busy_msg="Another magpie-admin command is changing this install: let it finish, then run this again."
    if command -v flock >/dev/null 2>&1; then
        { true >&8; } 2>/dev/null || exec 8>run/admin.lock
        flock -n 8 || fail "$_busy_msg"
        ADMIN_LOCKED=1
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
    ADMIN_LOCKED=1
}

# Let go of the lock before the run ends: a command that only reads, done
# getting missing files (logs would hold it as long as it follows).
release_lock() {
    [ "$ADMIN_LOCKED" = 1 ] || return 0
    if command -v flock >/dev/null 2>&1; then
        exec 8>&-
    else
        rm -rf "$HERE/run/admin.lock.d"
    fi
    ADMIN_LOCKED=0
}

# The version this folder runs, for getting its files: the one being
# installed or upgraded to ($1, when given), else the one in .env (read
# with sed: lib/_lib.sh's env_get may be one of the missing files).
own_version() {
    if [ -n "${1:-}" ]; then printf '%s' "$1"; return; fi
    sed -n 's/^OPENMAGPIE_VERSION=//p' .env 2>/dev/null | tail -n1
}

# 0 when every file files.txt lists is here.
has_all_files() {
    [ -f files.txt ] || return 1
    _hf_list="$(listed_files files.txt 2>/dev/null)" || return 1
    while read -r _hf_from _hf_to; do
        [ -z "$_hf_from" ] || [ -f "$_hf_to" ] || return 1
    done <<EOF
$_hf_list
EOF
}

# Install files this folder is missing, got for version $1 before anything
# runs; $2 says what to do after a failure. An install upgraded by an older
# magpie-admin has only the files that one knew of (it had no files.txt):
# the rest come now.
ensure_files() {
    has_all_files && return 0
    if [ ! -f .env ] && [ -z "$1" ]; then
        fail "This folder isn't an OpenMagpie install. Install one: curl -fsSL https://openmagpie.ai | sh"
    fi
    [ -n "$1" ] || fail "This install is missing some of its files, and its .env doesn't say which version it runs. Run its install again: curl -fsSL https://openmagpie.ai | sh"
    _ef_locked="$ADMIN_LOCKED"
    take_lock
    _stage="$(stage_bundle "$1" missing)" \
        || fail "This install is missing some of its files and couldn't download them for $1. Check the network, then $2."
    place_bundle "$_stage"
    [ "$_ef_locked" = 1 ] || release_lock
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

# The header above, down to the notes for developers (from "POSIX sh").
usage() {
    sed -n '3,/^# POSIX sh/p' "$HERE/magpie-admin.sh" | sed '$d' | sed 's/^# \{0,1\}//'
}

main() {
    _cmd="${1:-}"
    [ $# -gt 0 ] && shift
    case "$_cmd" in
        install | fetch | upgrade | finish-upgrade | status | versions | start | stop | restart | settings | set | unset | password | rotate-key | logs | backup | restore | import) ;;
        "" | help | -h | --help) usage; exit 0 ;;
        *) usage; fail "Unknown command: $_cmd" ;;
    esac
    # The commands that change the install take its lock; the ones that
    # only read it don't.
    case "$_cmd" in
        install | fetch | upgrade | finish-upgrade | start | stop | restart | set | unset | rotate-key | backup | restore | import)
            take_lock ;;
    esac
    # Every command but fetch needs the rest of the install files.
    case "$_cmd" in
        fetch) ;;
        install)
            _v="$(own_version "${1:-${OPENMAGPIE_VERSION:-}}")"
            ensure_files "$_v" "run the install again"
            ;;
        upgrade | finish-upgrade)
            _v="$(own_version "${1:-}")"
            ensure_files "$_v" "finish the upgrade: magpie-admin upgrade $_v"
            ;;
        *) ensure_files "$(own_version)" "run this again" ;;
    esac
    [ "$_cmd" = fetch ] || load_commands
    case "$_cmd" in
        install) cmd_install "$@" ;;
        fetch)
            [ -n "${1:-}" ] || fail "Name the version to fetch: magpie-admin fetch vX.Y.Z"
            _stage="$(stage_bundle "$1")" || fail "Couldn't get $1's install files (is it a release from 0.20.0 on?)."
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
    esac
}

main "$@"
