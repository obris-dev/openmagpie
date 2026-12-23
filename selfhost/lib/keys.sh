#!/bin/sh
#
# magpie-admin: The encryption key: the rotate-key command, and refusing to start
# while a key change is unfinished.
#
# Sourced (not run) by magpie-admin.sh: only function definitions. Uses
# HERE, run.sh's helpers and lib/rotate-secrets-key.sh.
#
# POSIX sh (shellcheck -s sh in pre-commit + CI).

# A key change that didn't finish: core would start on the wrong key.
not_rotating() {
    [ ! -f "$ROTATING_KEY_FILE" ] \
        || fail "A change of the encryption key didn't finish, so OpenMagpie can't start yet. Finish it: magpie-admin rotate-key"
}

# Change the encryption key: the checkout's make rotate-secrets-key, run
# with this install's settings (cut-off-safe; run it again to finish).
cmd_rotate_key() {
    require_started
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
