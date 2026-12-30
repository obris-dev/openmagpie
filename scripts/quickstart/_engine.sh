#!/bin/sh
#
# Engine (OpenAI-compatible LLM) setup, SOURCED after _lib.sh (whose
# env_get_default/env_set these build on) by the quickstart's run.sh and the
# self-hosted install's magpie-admin; the demo recorder sources it alone for
# engine_check. Just function definitions, no side effects.
#
# The engine talks to any backend over the OpenAI /v1 API, so setup only needs an
# endpoint, a key when it asks for one, and core's check (no backend identification).
#
# POSIX sh, like the rest of scripts/ (shellcheck -s sh in pre-commit + CI).


# Check the LLM at $1 with core's check (`manage.py check_llm`; `--local` to
# find one on this machine), the key in LLM_CHECK_KEY: from a checkout's
# apps/core, on this machine, calling localhost where core's container will
# (engine_host_alias). The self-hosted install, which has no checkout, defines
# its own (in core's container) after sourcing this.
engine_check_run() {
    _alias="$(engine_host_alias)"
    ( cd apps/core || exit 1
      LLM_LOCALHOST_ALIAS="$_alias" uv run --package openmagpie-core python manage.py check_llm "$1" < /dev/null )
}

# Where the check on this machine calls localhost: on Linux, Docker's bridge
# (what host.docker.internal is in core's container there), so an LLM that
# listens only on 127.0.0.1 fails here as it will for core; elsewhere Docker
# Desktop reaches this machine's loopback, so 127.0.0.1 (which also gives the
# check's words for a server on this machine, not a container's).
engine_host_alias() {
    if [ "$(uname -s)" = Linux ]; then
        docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}' 2>/dev/null || true
    else
        printf '%s' 127.0.0.1
    fi
}

# Check $1 with the key $2 and keep what the check said: ENGINE_CHECK_RAN (1
# when it ran: its answer has an ok, error or answers_at line), ENGINE_CHECK_OK
# (1 when it answers and takes the key), ENGINE_CHECK_MODELS (one per line),
# ENGINE_CHECK_ERROR, ENGINE_CHECK_FIELD (base_url or api_key) and
# ENGINE_CHECK_ANSWERS_AT (where it answers instead). The key goes by env,
# never argv, where `ps` would show it; stderr (uv, core's log) is dropped.
engine_check() {
    _cout="$(LLM_CHECK_KEY="${2:-}"; export LLM_CHECK_KEY; engine_check_run "$1" 2>/dev/null || true)"
    ENGINE_CHECK_RAN=""
    printf '%s\n' "$_cout" | grep -Eq '^(ok|error .+|answers_at .+)$' && ENGINE_CHECK_RAN=1
    ENGINE_CHECK_OK="$(printf '%s\n' "$_cout" | sed -n 's/^ok$/1/p' | sed -n '1p')"
    ENGINE_CHECK_MODELS="$(printf '%s\n' "$_cout" | sed -n 's/^model //p')"
    ENGINE_CHECK_ERROR="$(printf '%s\n' "$_cout" | sed -n 's/^error //p' | sed -n '1p')"
    ENGINE_CHECK_FIELD="$(printf '%s\n' "$_cout" | sed -n 's/^field //p' | sed -n '1p')"
    ENGINE_CHECK_ANSWERS_AT="$(printf '%s\n' "$_cout" | sed -n 's/^answers_at //p' | sed -n '1p')"
}

# The LLM on this machine, if one answers on the usual servers' ports, in
# ENGINE_FOUND_LOCAL (else empty); ENGINE_CHECK_RAN says whether it looked.
engine_find_local() {
    engine_check --local ""
    ENGINE_FOUND_LOCAL="$ENGINE_CHECK_ANSWERS_AT"
}

# $1's scheme://host:port, lowercased: the address a key belongs to.
engine_origin() {
    printf '%s' "$1" | sed -n 's|^\([A-Za-z][A-Za-z0-9+.-]*://[^/?#]*\).*|\1|p' | tr '[:upper:]' '[:lower:]'
}

# $1 with surrounding whitespace (a pasted key's trailing space, a CR from a
# Windows-edited .env) trimmed.
engine_trim() {
    printf '%s' "$1" | tr -d '\r' | sed 's/^[[:space:]]*//;s/[[:space:]]*$//'
}

# Read a key with echo off into _in_key, prompting $1. Echo comes back (and
# the run ends) on Ctrl-C too, so an interrupt never leaves the terminal
# without it; the caller's own INT handling (exit 130) is put back after.
engine_read_key() {
    printf '  %s' "$1" > /dev/tty
    trap 'stty echo 2>/dev/null; exit 130' INT
    stty -echo 2>/dev/null || true
    IFS= read -r _in_key < /dev/tty || [ -n "$_in_key" ] || _in_key=""
    stty echo 2>/dev/null || true
    trap 'exit 130' INT
    printf '\n' > /dev/tty
    _in_key="$(engine_trim "$_in_key")"
}

# ENGINE_BASE_URL is saved as typed: core reaches a localhost address on this
# machine (LLM_LOCALHOST_ALIAS), and so does the install's check in its container.
# A check on the HOST (which may not resolve host.docker.internal, esp. on Linux)
# reads a host.docker.internal one (an earlier .env's) as localhost. Remote/hosted
# URLs (api.openai.com, ...) are left untouched.
# Match only the WHOLE host (the name followed by `:`, `/`, or end-of-string), so
# `localhost.mycorp.com` isn't rewritten to `host.docker.internal.mycorp.com`.
# Three cases instead of an anchored alternation, which BSD sed (macOS) lacks.
engine_url_for_check() {
    printf '%s' "$1" | sed \
        -e 's#//host\.docker\.internal:#//localhost:#' -e 's#//host\.docker\.internal/#//localhost/#' -e 's#//host\.docker\.internal$#//localhost#' \
        -e 's#//127\.0\.0\.1:#//localhost:#' -e 's#//127\.0\.0\.1/#//localhost/#' -e 's#//127\.0\.0\.1$#//localhost#'
}

# Pick a model from a NON-EMPTY newline-separated list ($1) by number or by typing
# a listed id (the only caller, configure_engine, returns early before here when the
# list is empty). Parses by LINE (awk NR / sed Np / grep -xF), not IFS word-splitting,
# so a model id can't mis-split and it behaves the same in any shell. Prompts on
# /dev/tty (so menu text doesn't pollute the captured value); echoes the chosen id.
pick_model() {
    _models="$1"
    printf '%s\n' "$_models" | awk '{ printf "    %d) %s\n", NR, $0 }' > /dev/tty
    _count="$(printf '%s\n' "$_models" | wc -l | tr -d ' ')"
    while : ; do
        printf '  Which model? [1]: ' > /dev/tty
        IFS= read -r _sel < /dev/tty || [ -n "$_sel" ] || _sel=""
        _sel="${_sel:-1}"
        case "$_sel" in
            *[!0-9]*)
                # A typed id: accept only if it's actually in the list, so a stray
                # "skip" or a typo can't become ENGINE_MODEL; otherwise re-ask.
                if printf '%s\n' "$_models" | grep -qxF "$_sel"; then
                    printf '%s' "$_sel"
                    return
                fi
                printf '    "%s" is not in the list; pick a number or a listed id\n' "$_sel" > /dev/tty
                continue
                ;;
        esac
        if [ "$_sel" -ge 1 ] && [ "$_sel" -le "$_count" ]; then
            printf '%s\n' "$_models" | sed -n "${_sel}p"  # the Nth listed id
            return
        fi
        printf '    pick 1-%s, or type a model id\n' "$_count" > /dev/tty  # out of range -> re-ask
    done
}

# Resolve ENGINE_BASE_URL/MODEL/API_KEY into the env file BEFORE `up` (so the
# container reads the final config). Interactive: ask where the LLM is (pre-filled
# with the local one if one answers), check it, ask for a key only when it wants
# one (or, on an https address that took none, once, optionally), offer the
# address it answers at when the typed one fails, then pick a model from what it
# serves. A key is only sent to, and saved with, the address it was given for.
# When the check can't run, it asks plainly (address, optional key, model) and
# saves what's typed. Non-interactive: keep whatever .env has (the example
# defaults boot fine). The API key is never echoed.
configure_engine() {
    _envf="${OPENMAGPIE_ENV_FILE:-apps/core/.env}"
    [ -t 1 ] && [ -r /dev/tty ] || return 0

    _cur_url="$(env_get_default ENGINE_BASE_URL)"
    printf '\n  Looking for an LLM on this machine ...\n' > /dev/tty
    engine_find_local
    # Whether the check runs at all: when it doesn't, setup just asks.
    _plain=1
    [ -n "$ENGINE_CHECK_RAN" ] && _plain=0
    _found_local="$ENGINE_FOUND_LOCAL"
    # Default to the local LLM if one answers, else the current .env value
    # (normalized to localhost for the host-side check + prompt).
    _default="$_found_local"
    [ -n "$_default" ] || _default="$(engine_url_for_check "$_cur_url")"

    # Color the copy-paste bits (URLs, commands), same convention as run.sh's
    # summary. The tty guard above already returned on non-interactive runs,
    # so stdout here is a terminal.
    _KEY=$(printf '\033[1;36m'); _BOLD=$(printf '\033[1m'); _OFF=$(printf '\033[0m')

    printf '\n%s\n' "${_BOLD}Where is your LLM running?${_OFF}"
    printf '%s\n' "  OpenMagpie scores posts with YOUR LLM, over an ${_KEY}OpenAI-compatible /v1${_OFF} endpoint."
    if [ -n "$_found_local" ]; then
        printf '%s\n' "  Found one on this machine at ${_KEY}${_found_local}${_OFF}; press Enter to use it."
    else
        [ "$_plain" = 1 ] || printf '%s\n' "  None answered on this machine's usual ports (Ollama, LM Studio, vLLM, llama.cpp, ...)."
        printf '%s\n' "  Your options:"
        printf '%s\n' "    - run one locally: install Ollama (${_KEY}https://ollama.com/download${_OFF}), run ${_KEY}ollama pull qwen2.5:7b${_OFF}, then press Enter here"
        printf '%s\n' "    - use a hosted API: paste its base URL, e.g. ${_KEY}https://api.openai.com/v1${_OFF}; it asks for your key"
        printf '%s\n' "    - type ${_KEY}skip${_OFF} to set this up later (the stack still boots; nothing gets scored until an LLM is configured)"
    fi
    _skipped=0
    # The key .env already has (a returning user's), for its own address only.
    _saved_key="$(engine_trim "$(env_get ENGINE_API_KEY "$_envf")")"
    _saved_origin="$(engine_origin "$(engine_url_for_check "$_cur_url")")"
    # A key typed here, for the address it was typed for.
    _typed_key=""; _typed_origin=""
    # The address an optional key was already offered for.
    _offered_origin=""
    # An address to check next without asking (after a key is given).
    _next_url=""
    while : ; do
        if [ -n "$_next_url" ]; then
            _url="$_next_url"
            _next_url=""
        else
            printf '  URL, or "skip" [%s]: ' "$_default" > /dev/tty
            IFS= read -r _in_url < /dev/tty || [ -n "$_in_url" ] || _in_url="skip"
            _url="$(engine_trim "${_in_url:-$_default}")"
            case "$_url" in skip | SKIP) _skipped=1; break ;; esac
        fi
        # The key that belongs to this address: one typed for it, else .env's
        # when it's .env's address, else none.
        _origin="$(engine_origin "$_url")"
        if [ -n "$_typed_key" ] && [ "$_origin" = "$_typed_origin" ]; then
            _key="$_typed_key"
        elif [ "$_origin" = "$_saved_origin" ]; then
            _key="$_saved_key"
        else
            _key=""
        fi
        [ "$_plain" = 1 ] && break

        printf '  Checking %s ...\n' "$_url" > /dev/tty
        engine_check "$_url" "$_key"
        if [ -z "$ENGINE_CHECK_RAN" ]; then
            _plain=1
            break
        fi
        if [ -n "$ENGINE_CHECK_OK" ]; then
            if [ -z "$_key" ] && [ "$_origin" != "$_offered_origin" ]; then
                case "$_url" in
                    https://*)
                        # A hosted API whose model list takes no key may still
                        # want one for judging: offer it once.
                        _offered_origin="$_origin"
                        engine_read_key 'API key (blank if it needs none): '
                        if [ -n "$_in_key" ]; then
                            _typed_key="$_in_key"; _typed_origin="$_origin"
                            _next_url="$_url"
                            continue
                        fi
                        ;;
                esac
            fi
            [ -n "$ENGINE_CHECK_MODELS" ] && break
            printf '  ! It answers, but serves no models: pull one, e.g. %s\n' "${_KEY}ollama pull qwen2.5:7b${_OFF}" > /dev/tty
            _default="$_url"
            continue
        fi
        printf '  ! %s\n' "${ENGINE_CHECK_ERROR:-No OpenAI-compatible LLM answered at $_url.}" > /dev/tty

        if [ "$ENGINE_CHECK_FIELD" = api_key ]; then
            # It wants a key, or refused the one tried: ask for one.
            engine_read_key 'API key (blank to change the address): '
            _default="$_url"
            if [ -n "$_in_key" ]; then
                _typed_key="$_in_key"; _typed_origin="$_origin"
                _next_url="$_url"
            fi
            continue
        fi

        if [ -n "$ENGINE_CHECK_ANSWERS_AT" ]; then
            printf '  Found one at %s.\n' "${_KEY}${ENGINE_CHECK_ANSWERS_AT}${_OFF}" > /dev/tty
            _default="$ENGINE_CHECK_ANSWERS_AT"
            continue
        fi
        _default="$_url"
        if [ -n "$_found_local" ]; then
            # The intro showed only the server it found, so this is the one
            # place the options appear (the found-then-died case).
            printf '      - no LLM running yet? quickest local start: install Ollama (%s), then: %s\n' \
                "${_KEY}https://ollama.com/download${_OFF}" "${_KEY}ollama pull qwen2.5:7b${_OFF}" > /dev/tty
            printf '      - or use a hosted /v1, e.g. %s\n' "${_KEY}https://api.openai.com/v1${_OFF}" > /dev/tty
        else
            printf '      - no LLM running yet? see the options above (run one locally, use a hosted /v1, or skip)\n' > /dev/tty
        fi
    done

    # Skipped (no LLM): leave .env entirely untouched (writing the last typed,
    # unreachable URL would clobber a returning user's good config), and don't ask
    # for a model. The first account then starts with whatever .env already has,
    # or with no LLM connection.
    if [ "$_skipped" = 1 ]; then
        printf '  Continuing without configuring an LLM; %s left as-is. Without an LLM in it, the account starts with no LLM connection: add one to the account when ready.\n' "$_envf" > /dev/tty
        return 0
    fi
    if [ "$_plain" = 1 ]; then
        # No check to go by: take the key and model as typed.
        engine_read_key 'API key (blank if it needs none): '
        [ -n "$_in_key" ] && _key="$_in_key"
        printf '  Model (blank to set it later): ' > /dev/tty
        IFS= read -r _model < /dev/tty || [ -n "$_model" ] || _model=""
        _model="$(engine_trim "$_model")"
    else
        _model="$(pick_model "$ENGINE_CHECK_MODELS")"
    fi

    env_set ENGINE_BASE_URL "$_url" "$_envf"
    [ -n "$_model" ] && env_set ENGINE_MODEL "$_model" "$_envf"
    # The key goes with its address: a new address with no key clears the
    # old one, so it isn't sent to a server it wasn't given for. (env_set
    # chmod 600's the file.)
    if [ -n "$_key" ]; then
        env_set ENGINE_API_KEY "$_key" "$_envf"
    elif [ "$_origin" != "$_saved_origin" ] && [ -n "$_saved_key" ]; then
        env_set ENGINE_API_KEY "" "$_envf"
    fi

    # Summarize the STORED config, not just this run's input.
    _stored_model="$(env_get ENGINE_MODEL "$_envf")"
    _masked="(none)"
    [ -n "$(env_get ENGINE_API_KEY "$_envf")" ] && _masked="****"
    printf '  Using LLM: url=%s model=%s key=%s\n' "$_url" "${_stored_model:-<unset>}" "$_masked"
}
