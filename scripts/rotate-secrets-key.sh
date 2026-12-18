#!/bin/sh
#
# Change the key that encrypts stored account secrets (connections, saved
# webhooks), for when it may have leaked. You pass nothing in: this generates
# the new key, re-encrypts what's stored with it (a batch at a time), writes it
# into apps/core/.env in place of the old one, and starts core again.
#   make rotate-secrets-key        (or: ./scripts/rotate-secrets-key.sh)
#
# Core is stopped while it runs, so nothing saves under the old key meanwhile.
# A new key doesn't undo a leak of the database along with the old key: then
# the credentials themselves need replacing where they were issued.
#
# Safe to cut off at any point: the new key is written to disk
# (apps/core/.rotating-secrets-key, owner-only, git-ignored, just the key, so no
# env loader reads it) before anything is re-encrypted, and removed only once
# apps/core/.env holds it. Re-encrypting goes a batch at a time, so a run that
# stops partway leaves some secrets under each key, with core stopped: run it
# again and it finishes with the same key. Only a failure that changed nothing
# drops the new key and starts core on the current one.
#
# POSIX sh, like the rest of scripts/ (shellcheck -s sh in pre-commit + CI).
set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# shellcheck source=/dev/null
. ./scripts/quickstart/_lib.sh

if [ -t 1 ]; then RED="$(printf '\033[0;31m')"; NC="$(printf '\033[0m')"; else RED=''; NC=''; fi
info() { printf '%s\n' "  $1"; }
fail() { printf '\n%s\n\n' "  ${RED}x $1${NC}" >&2; exit 1; }

[ -f apps/core/.env ] || fail "No apps/core/.env here. Run this from your OpenMagpie checkout."
[ -n "$(env_get SECRETS_ENCRYPTION_KEY apps/core/.env)" ] \
    || fail "apps/core/.env has no SECRETS_ENCRYPTION_KEY yet, so there's nothing to change. Run make upgrade (it adds one)."
command -v docker >/dev/null 2>&1 || fail "Docker is required."

PENDING="$ROTATING_KEY_FILE"
# The one-off container a rotation runs in, by a fixed name: a second run
# (another terminal, or one whose client was killed while its container kept
# going) finds it and is refused, never racing it.
ROTATOR=openmagpie-rotate-secrets
if [ -n "$(docker ps -q --filter "name=^${ROTATOR}\$")" ]; then
    fail "A key change is running already (container ${ROTATOR}). Let it finish, or stop it (docker rm -f ${ROTATOR}) and run this again."
fi
docker rm -f "$ROTATOR" >/dev/null 2>&1 || true # a stopped leftover holds the name

# The one-off core container rotate_secrets runs in: the new key reaches it
# only through its environment (never an argument); the current key is the
# .env's, as always.
rotate_secrets() {
    _rs_key="$1"
    shift
    SECRETS_NEW_ENCRYPTION_KEY="$_rs_key" docker compose run --rm -T --name "$ROTATOR" -e SECRETS_NEW_ENCRYPTION_KEY core \
        uv run --package openmagpie-core python apps/core/manage.py rotate_secrets "$@"
}

# Core stopped, after asking any job pass running in it to stop first, so
# none is cut off holding its lock (best effort: core may be down already).
stop_core() {
    manage stop_due_jobs >/dev/null 2>&1 || true
    docker compose stop core
}

# The stored secrets use the new key: the .env has to say so before core starts.
finish() {
    if ! env_set SECRETS_ENCRYPTION_KEY "$1" apps/core/.env; then
        fail "Stored secrets now use a new key, but writing it to apps/core/.env failed. Core stays stopped and the key is kept in ${PENDING}: fix the .env (permissions, disk space) and run make rotate-secrets-key again to finish."
    fi
    rm -f "$PENDING"
    info "Saved the new key to apps/core/.env (the old one is gone)."
    info "Starting core..."
    docker compose up -d --wait core || fail "Core didn't come back up (see: docker compose logs core)."
    info "Done. The old key no longer opens anything."
}

# Re-encrypt with `$1`, then finish. On a failure (its container gone first,
# so nothing re-encrypts after the answer), ask which key the stored secrets
# use: none moved -> the new key goes and core starts on the current one; all
# moved -> finish; some -> core stays stopped and the key stays on disk.
rotate_with() {
    info "Re-encrypting stored secrets with the new key..."
    if rotate_secrets "$1"; then
        finish "$1"
        return
    fi
    docker rm -f "$ROTATOR" >/dev/null 2>&1 || true
    state=""
    if said="$(rotate_secrets "$1" --state)"; then
        state="$(printf '%s\n' "$said" | tail -1)"
    fi
    case "$state" in
        current)
            rm -f "$PENDING"
            docker compose up -d --wait core \
                || fail "Re-encrypting failed before changing anything, and core didn't come back up (see: docker compose logs core)."
            fail "Re-encrypting failed before changing anything: the current key still opens everything and core is back up."
            ;;
        new | none)
            info "Every stored secret uses the new key already: finishing."
            finish "$1"
            ;;
        *)
            fail "Re-encrypting stopped partway. Core stays stopped and the new key is kept in ${PENDING}: run make rotate-secrets-key again to finish."
            ;;
    esac
}

# A rotation cut off before: finish it with the key it started, by which key
# the stored secrets use now.
if [ -f "$PENDING" ]; then
    pending_key="$(cat "$PENDING")"
    info "Found a key change that didn't finish. Checking which key the stored secrets use..."
    if [ "$pending_key" = "$(env_get SECRETS_ENCRYPTION_KEY apps/core/.env)" ]; then
        # It got as far as the .env: only the clean-up was left.
        rm -f "$PENDING"
        docker compose up -d --wait core || fail "Core didn't come back up (see: docker compose logs core)."
        info "Done. It had finished; only a leftover file was cleared."
        exit 0
    fi
    stop_core
    said="$(rotate_secrets "$pending_key" --state)" \
        || fail "Couldn't check which key the stored secrets use. Core stays stopped and the new key is kept in ${PENDING}: run make rotate-secrets-key again."
    state="$(printf '%s\n' "$said" | tail -1)"
    case "$state" in
        new | none)
            info "They use the new key: finishing."
            finish "$pending_key"
            ;;
        current | mixed)
            info "Finishing it with the key it started (${state})."
            rotate_with "$pending_key"
            ;;
        *)
            fail "Unexpected answer from rotate_secrets --state (${state}). Core stays stopped and the new key is kept in ${PENDING}: run make rotate-secrets-key again."
            ;;
    esac
    exit 0
fi

new_key="$(new_fernet_key)" || fail "$KEY_GENERATION_FAILED"
# On disk before anything uses it, so an interruption can't lose it; written
# whole to a temp file and moved into place, so a re-run never finds half a key.
(umask 077 && printf '%s\n' "$new_key" > "${PENDING}.tmp") || fail "Couldn't write ${PENDING} (disk full? permissions?). Nothing changed."
mv "${PENDING}.tmp" "$PENDING" || fail "Couldn't write ${PENDING} (disk full? permissions?). Nothing changed."

info "Stopping core..."
stop_core

rotate_with "$new_key"
