#!/bin/sh
#
# Generic helpers, SOURCED (not executed) by scripts/quickstart/{run,seed,tick}.sh,
# scripts/{upgrade,rotate-secrets-key}.sh and make/local.mk (`sh -c '. ...'`), so
# the shared logic lives in one place
# rather than duplicated with a keep-in-sync comment. Engine (LLM) setup is its
# own file, _engine.sh (sourced only by run.sh). Just function definitions, no
# side effects (no set -eu / cd) so the sourcing script stays in control.
#
# POSIX sh, like the rest of scripts/ (shellcheck -s sh in pre-commit + CI).

# Run a Django management command in the core container.
manage() { docker compose exec -T core uv run --package openmagpie-core python apps/core/manage.py "$@"; }

# True (exit 0) when $1 is a truthy boolean string: 1/true/yes/on,
# case-insensitive. Everything else (false/0/empty/unset/garbage) is false, so an
# ambiguous value fails safe. SKIP_DATA_SEED is parsed through this in both
# run.sh and seed.sh.
is_truthy() {
    case "$(printf '%s' "${1:-}" | tr '[:upper:]' '[:lower:]')" in
        1 | true | yes | on) return 0 ;;
        *) return 1 ;;
    esac
}

# Read the value of KEY=$1 from env file $2 (last uncommented assignment wins);
# empty if absent. NB: KEY is used as a grep REGEX: pass only a literal
# variable name (letters, digits, underscores; no regex metacharacters).
env_get() {
    grep "^$1=" "$2" 2>/dev/null | tail -1 | cut -d= -f2-
}

# Read KEY=$1 from the env file, falling back to its example - the SINGLE
# source for the shipped defaults, so the scripts don't re-hardcode (and drift
# from) the default URL/model that already live there. A checkout's are
# apps/core/.env and .env.example; the self-hosted install sets ENV_FILE and
# ENV_EXAMPLE_FILE to its own.
env_get_default() {
    _v="$(env_get "$1" "${ENV_FILE:-apps/core/.env}")"
    [ -n "$_v" ] || _v="$(env_get "$1" "${ENV_EXAMPLE_FILE:-apps/core/.env.example}")"
    printf '%s' "$_v"
}

# Set KEY=$1 to VALUE=$2 in env file $3, via a temp file (atomic mv). Drops any
# existing uncommented assignment and appends the new one; a commented
# "# KEY=..." default line is left in place. Value is written verbatim (no shell
# expansion), so URLs/keys with special chars are safe.
#
# Returns 0 only when the file ends up holding the value (read back after the
# swap), so a caller deleting the only other copy of a key can trust it. A
# failed write (a full disk, no permission) fails before the swap and leaves
# the file as it was, never a cut-short copy in its place.
env_set() {
    _es_tmp="$3.tmp.$$"
    # grep -v exits 1 when no line is left (an empty file, or only KEY=): the
    # right result. 2 or more is an error (a failed read or write).
    if ! { grep -v "^$1=" "$3" || [ $? -eq 1 ]; } > "$_es_tmp"; then
        rm -f "$_es_tmp"
        return 1
    fi
    if ! printf '%s=%s\n' "$1" "$2" >> "$_es_tmp"; then
        rm -f "$_es_tmp"
        return 1
    fi
    # The mv swaps the inode, so the new file would otherwise inherit the umask
    # default (often 644). .env can hold ENGINE_API_KEY, so lock it owner-only
    # HERE (every write), not just at one caller's tail.
    chmod 600 "$_es_tmp" 2>/dev/null || true
    mv "$_es_tmp" "$3" || { rm -f "$_es_tmp"; return 1; }
    # Read back: what's on disk is what was asked for.
    [ "$(env_get "$1" "$3")" = "$2" ]
}

# N random bytes, base64 on one line (base64 wraps long output on some systems;
# dd, not `head -c`, which POSIX doesn't have).
random_b64() {
    dd if=/dev/urandom bs="$1" count=1 2>/dev/null | base64 | tr -d '\n'
}

# A new key of `$1` random bytes, url-safe base64, printed; or a failure when
# what came out isn't one (a pipeline's status is its last command's, so a dd
# or base64 that failed would otherwise pass as an empty or short key).
new_key() {
    _nk="$(random_b64 "$1" | tr '+/' '-_')"
    case "$_nk" in
        "" | *[!A-Za-z0-9_=-]*) return 1 ;;
    esac
    # base64: 4 characters for every 3 bytes, the last group padded.
    _nk_groups=$(( ($1 + 2) / 3 ))
    [ "${#_nk}" -eq $(( _nk_groups * 4 )) ] || return 1
    printf '%s\n' "$_nk"
}

# A Fernet key: 32 random bytes (44 characters).
new_fernet_key() {
    new_key 32
}

KEY_GENERATION_FAILED="Couldn't generate a key (dd and base64 are needed): nothing was written."

# A fresh .env (`$1`, apps/core/.env by default) gets its OWN secrets, not
# .env.example's public placeholders: a Django secret key and a Fernet key
# for SECRETS_ENCRYPTION_KEY. Only for a .env created just now: replacing
# the encryption key of one in use would leave what it sealed unreadable.
fresh_local_secrets() {
    _fls_env="${1:-apps/core/.env}"
    if ! _fls_django="$(new_key 48)" || ! _fls_fernet="$(new_fernet_key)"; then
        echo "$KEY_GENERATION_FAILED" >&2
        return 1
    fi
    if ! env_set DJANGO_SECRET_KEY "$(printf '%s' "$_fls_django" | tr -d '=')" "$_fls_env" \
        || ! env_set SECRETS_ENCRYPTION_KEY "$_fls_fernet" "$_fls_env"; then
        echo "Couldn't write ${_fls_env} (disk full? permissions?): fix that and run this again." >&2
        return 1
    fi
}

# Settings a release requires that an older apps/core/.env lacks. Today:
# SECRETS_ENCRYPTION_KEY (core won't boot without it, and a new key can't
# open what the old one sealed). `env_missing` says whether any is missing;
# `ensure_env` adds it in place (run by the quickstart, every upgrade, and
# `make up` / `make build`; a no-op once they're there, and a value already
# set is never replaced). Neither touches a checkout with no .env.
env_missing() {
    [ -f apps/core/.env ] && [ -z "$(env_get SECRETS_ENCRYPTION_KEY apps/core/.env)" ]
}
ensure_env() {
    if env_missing; then
        if ! _ee_key="$(new_fernet_key)"; then
            echo "$KEY_GENERATION_FAILED" >&2
            return 1
        fi
        if ! env_set SECRETS_ENCRYPTION_KEY "$_ee_key" apps/core/.env; then
            echo "Couldn't add SECRETS_ENCRYPTION_KEY to apps/core/.env (disk full? permissions?): fix that and run this again." >&2
            return 1
        fi
        echo "Added SECRETS_ENCRYPTION_KEY to apps/core/.env (keep it: stored secrets need it)"
    fi
}

# A key change (`make rotate-secrets-key`) that didn't finish leaves its new
# key in this file, and some stored secrets may already use it: core must not
# start on the old key in .env until the change is finished. Core's own
# container command refuses to start while it's there (docker-compose.yml, so
# every way up is covered); the make targets and scripts ask
# `refuse_while_rotating` first too, to say it before anything runs.
ROTATING_KEY_FILE=apps/core/.rotating-secrets-key
refuse_while_rotating() {
    [ -f "$ROTATING_KEY_FILE" ] || return 0
    echo "Core can't start yet: a change of the encryption key didn't finish (${ROTATING_KEY_FILE} is still there)." >&2
    echo "Some stored secrets may already use the new key, so core would start on the wrong one." >&2
    echo "Finish it with: make rotate-secrets-key" >&2
    return 1
}

# Whether the core service is up (`docker compose ps` lists it as running).
core_running() {
    docker compose ps --status running --services 2>/dev/null | grep -qx core
}
