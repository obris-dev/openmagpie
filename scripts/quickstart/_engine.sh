#!/bin/sh
#
# Engine (OpenAI-compatible LLM) setup for the quickstart, SOURCED by run.sh
# (after _lib.sh, whose env_get_default/env_set these build on). Kept out of
# run.sh so the orchestrator stays a readable top-to-bottom flow. Just function
# definitions, no side effects.
#
# The engine talks to any backend over the OpenAI /v1 API, so setup only needs an
# endpoint + (maybe) a key + a validate call - no backend identification.
#
# POSIX sh, like the rest of scripts/ (shellcheck -s sh in pre-commit + CI).

# Validate + list models at $1 (optional API key $2): echo the model ids one per
# line, empty on any failure (unreachable/auth/none). The probe lives in the
# Python module engine.scripts.probe (httpx-only, Django-free); the shell shells
# out so it never re-implements it. Runs from apps/core so `-m engine.scripts.probe`
# resolves the `engine` package (callers are cd'd to repo root). Stderr is parsed
# for the probe's `probe: <reason>` diagnostic line (emitted on any failure) and
# stashed in the global ENGINE_PROBE_REASON so the caller can surface WHY the
# probe came back empty - "no LLM reached" alone left a tester with a healthy
# `ollama serve` but no model pulled with no way to tell. uv's own chatter (sync
# progress, warnings) is swallowed; it isn't actionable here.
# Run the probe (engine.scripts.probe) on URL $1, the key in ENGINE_PROBE_KEY:
# from a checkout's apps/core. The self-hosted install, which has no checkout,
# defines its own (the core image's copy) after sourcing this file.
engine_probe_run() {
    ( cd apps/core || exit 1; uv run --package openmagpie-core python -m engine.scripts.probe "$1" )
}

engine_probe_models() {
    ENGINE_PROBE_REASON=""
    _perr="$(mktemp 2>/dev/null || printf '/tmp/openmagpie-probe.%s' "$$")"
    # Pass the key via ENGINE_PROBE_KEY (env), NOT a positional arg, so it never
    # lands in process argv where `ps`/`/proc/<pid>/cmdline` would leak it.
    _pout="$(ENGINE_PROBE_KEY="${2:-}" engine_probe_run "$1" 2>"$_perr" || true)"
    # The probe namespaces its diagnostic with `probe: ` so it's findable amid
    # whatever uv prints; take the first one (the probe emits at most one).
    ENGINE_PROBE_REASON="$(sed -n 's/^probe: //p' "$_perr" 2>/dev/null | sed -n '1p')"
    rm -f "$_perr" 2>/dev/null || true
    printf '%s' "$_pout"
}

# Echo the first common local /v1 endpoint that answers GET /v1/models, else
# nothing. A dumb reachability probe (no backend identification) to pre-fill the
# setup default. Needs curl; silent no-op without it.
engine_find_local() {
    command -v curl >/dev/null 2>&1 || return 0
    for base in http://localhost:11434/v1 http://localhost:8000/v1 http://localhost:1234/v1 http://localhost:8080/v1; do
        if curl -fsS -m 1 "$base/models" >/dev/null 2>&1; then
            printf '%s' "$base"
            return 0
        fi
    done
}

# host <-> container URL translation. The probe runs on the HOST (which may not
# resolve host.docker.internal, esp. on Linux); ENGINE_BASE_URL is consumed by the
# CONTAINER (which reaches the host via host.docker.internal, see compose
# extra_hosts). Remote/hosted URLs (api.openai.com, ...) are left untouched.
# Match only the WHOLE host (the name followed by `:`, `/`, or end-of-string), so
# `localhost.mycorp.com` isn't rewritten to `host.docker.internal.mycorp.com`.
# Three cases instead of an anchored alternation, which BSD sed (macOS) lacks.
engine_url_for_probe() {
    printf '%s' "$1" | sed \
        -e 's#//host\.docker\.internal:#//localhost:#' -e 's#//host\.docker\.internal/#//localhost/#' -e 's#//host\.docker\.internal$#//localhost#' \
        -e 's#//127\.0\.0\.1:#//localhost:#' -e 's#//127\.0\.0\.1/#//localhost/#' -e 's#//127\.0\.0\.1$#//localhost#'
}
engine_url_for_save() {
    printf '%s' "$1" | sed \
        -e 's#//localhost:#//host.docker.internal:#' -e 's#//localhost/#//host.docker.internal/#' -e 's#//localhost$#//host.docker.internal#' \
        -e 's#//127\.0\.0\.1:#//host.docker.internal:#' -e 's#//127\.0\.0\.1/#//host.docker.internal/#' -e 's#//127\.0\.0\.1$#//host.docker.internal#'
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
        IFS= read -r _sel < /dev/tty || _sel=""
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

# Resolve ENGINE_BASE_URL/MODEL/API_KEY into apps/core/.env BEFORE `up` (so the
# container reads the final config). Interactive: ask where the LLM is (pre-filled
# with a reachable local endpoint if one's up), the key, then validate + pick a
# model from its /v1/models. Non-interactive: keep whatever .env has (the example
# defaults boot fine). The API key is never echoed.
configure_engine() {
    _envf="${OPENMAGPIE_ENV_FILE:-apps/core/.env}"
    [ -t 1 ] && [ -r /dev/tty ] || return 0

    _cur_url="$(env_get_default ENGINE_BASE_URL)"
    # Default to a reachable local endpoint if one's up, else the current .env
    # value (normalized to localhost for the host-side probe + prompt). Keep
    # whether the probe FOUND anything: the intro must say which situation the
    # user is in, because the pre-filled default looks identical either way
    # and a user with no LLM running otherwise retries URL variants against
    # nothing (a real support case).
    _found_local="$(engine_find_local)"
    _default="$_found_local"
    [ -n "$_default" ] || _default="$(engine_url_for_probe "$_cur_url")"

    # Color the copy-paste bits (URLs, commands), same convention as run.sh's
    # summary. The tty guard above already returned on non-interactive runs,
    # so stdout here is a terminal.
    _KEY=$(printf '\033[1;36m'); _BOLD=$(printf '\033[1m'); _OFF=$(printf '\033[0m')

    printf '\n%s\n' "${_BOLD}Where is your LLM running?${_OFF}"
    printf '%s\n' "  OpenMagpie scores posts with YOUR LLM, over an ${_KEY}OpenAI-compatible /v1${_OFF} endpoint."
    if [ -n "$_found_local" ]; then
        printf '%s\n' "  Found a local server at ${_KEY}${_found_local}${_OFF}; press Enter to use it."
    else
        printf '%s\n' "  No local server answered on the usual ports (Ollama 11434, vLLM 8000, LM Studio 1234, llama.cpp 8080),"
        printf '%s\n' "  so the default below is only a suggestion. Your options:"
        printf '%s\n' "    - run one locally: install Ollama (${_KEY}https://ollama.com/download${_OFF}), run ${_KEY}ollama pull qwen2.5:7b${_OFF}, then press Enter here"
        printf '%s\n' "    - use a hosted API: paste its base URL, e.g. ${_KEY}https://api.openai.com/v1${_OFF}, and give your API key at the key prompt"
        printf '%s\n' "    - type ${_KEY}skip${_OFF} to set this up later (the stack still boots; nothing gets scored until an LLM is configured)"
    fi
    _skipped=0
    # An address typed at the retry question (below) is tried as it is.
    _next_url=""
    while : ; do
        if [ -n "$_next_url" ]; then
            _url="$_next_url"
            _next_url=""
        else
            printf '  URL [%s]: ' "$_default" > /dev/tty
            IFS= read -r _in_url < /dev/tty || _in_url=""
            _url="$(printf '%s' "${_in_url:-$_default}" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
        fi

        # Blank keeps the existing key (used by BOTH the probe below and the
        # write), so a returning hosted user who presses Enter doesn't blank their
        # key or fail the probe. "none" when there's nothing to keep.
        _cur_key="$(env_get ENGINE_API_KEY "$_envf")"
        [ -n "$_cur_key" ] && _khint="****, Enter keeps it" || _khint="none"
        printf '  API key (blank for a local server) [%s]: ' "$_khint" > /dev/tty
        # Read the key with echo off; restore it (and abort) on Ctrl-C too, so an
        # interrupt mid-prompt never leaves the terminal stuck with echo disabled.
        trap 'stty echo 2>/dev/null; exit 130' INT
        stty -echo 2>/dev/null || true
        IFS= read -r _key < /dev/tty || _key=""
        stty echo 2>/dev/null || true
        trap - INT
        printf '\n' > /dev/tty
        # Trim whitespace: an invisible trailing space on a pasted (masked) key
        # would otherwise cause a baffling probe-retry loop.
        _key="$(printf '%s' "${_key:-$_cur_key}" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"

        printf '  Checking %s ...\n' "$_url" > /dev/tty
        _models="$(engine_probe_models "$_url" "$_key")"
        [ -n "$_models" ] && break

        # Common gotcha: an OpenAI base URL ends in /v1. If the bare URL found
        # nothing but adding /v1 does, adopt it (capture the list from that probe
        # so we don't re-hit the server).
        case "$_url" in
            */v1 | */v1/) ;;
            *)
                _try="${_url%/}/v1"
                _models="$(engine_probe_models "$_try" "$_key")"
                if [ -n "$_models" ]; then
                    printf '  -> found it at %s (OpenAI base URLs end in /v1); using that.\n' "$_try" > /dev/tty
                    _url="$_try"
                    break
                fi
                ;;
        esac

        # Still nothing. Surface the usual URL mistakes (we found them confusing
        # to debug blind), flagging the ones that look off, before re-prompting.
        # The LLM is optional - the stack boots either way - so "skip" continues.
        printf '  ! no OpenAI-compatible LLM reached at %s. Check:\n' "$_url" > /dev/tty
        # Lead with the probe's own diagnosis when it gave one (set by
        # engine_probe_models; empty when uv/python never got far enough, e.g. a
        # missing apps/core or a sync crash). Concrete - "rejected the request
        # (HTTP 401)", "reached <url>, but it lists no models" - so the user
        # doesn't have to guess between the generic bullets below.
        [ -n "${ENGINE_PROBE_REASON:-}" ] && printf '      - %s\n' "$ENGINE_PROBE_REASON" > /dev/tty
        case "$_url" in
            http://* | https://*) ;;
            *) printf '      - scheme: prefix it with http:// (or https://)\n' > /dev/tty ;;
        esac
        _auth="${_url#*://}"
        _auth="${_auth%%/*}"
        # No port on a plain http:// address (a local or LAN server, where
        # it's almost always needed; a hosted https:// one needs none): name
        # Ollama's on this host, and offer it as the next try.
        _suggest=""
        case "$_auth" in
            *:*) ;;
            *)
                case "$_url" in
                    http://*)
                        _suggest="http://$_auth:11434/v1"
                        printf '      - port: none given. Ollama'"'"'s is 11434: %s (vLLM :8000, LM Studio :1234, llama.cpp :8080)\n' \
                            "${_KEY}${_suggest}${_OFF}" > /dev/tty
                        ;;
                esac
                ;;
        esac
        case "$_url" in
            */v1 | */v1/) ;;
            *) printf '      - path: OpenAI base URLs end in /v1\n' > /dev/tty ;;
        esac
        printf '      - is the server running and reachable from this machine?\n' > /dev/tty
        # The "no LLM at all" exit ramp. When nothing was detected, the intro
        # already listed the options a few lines up, so a pointer avoids
        # repeating them under every retry; when a server WAS found, the
        # intro showed only "Found a local server", so this block is the one
        # place the options can appear (the found-then-died case).
        if [ -n "$_found_local" ]; then
            printf '      - no LLM running yet? quickest local start: install Ollama (%s), then: %s\n' \
                "${_KEY}https://ollama.com/download${_OFF}" "${_KEY}ollama pull qwen2.5:7b${_OFF}" > /dev/tty
            printf '      - or use a hosted /v1, e.g. %s with your API key\n' \
                "${_KEY}https://api.openai.com/v1${_OFF}" > /dev/tty
        else
            printf '      - no LLM running yet? see the options above (run one locally, use a hosted /v1, or skip)\n' > /dev/tty
        fi
        printf '    Re-enter the endpoint, or type "skip" to continue without one [retry]: ' > /dev/tty
        IFS= read -r _ans < /dev/tty || _ans="skip"
        _ans="$(printf '%s' "$_ans" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
        case "$_ans" in
            skip | SKIP) _skipped=1; break ;;
            # An address typed here: tried next, as it is.
            http://* | https://*) _next_url="$_ans"; _default="$_ans" ;;
            # Re-loop with the port suggestion pre-filled, or what they typed.
            *) _default="${_suggest:-$_url}" ;;
        esac
    done

    # Skipped (no LLM): leave .env entirely untouched (writing the last typed,
    # unreachable URL would clobber a returning user's good config), and don't ask
    # for a model. The first account then starts with whatever .env already has,
    # or with no LLM connection.
    if [ "$_skipped" = 1 ]; then
        printf '  Continuing without configuring an LLM; %s left as-is. Without an LLM in it, the account starts with no LLM connection: add one to the account when ready.\n' "$_envf" > /dev/tty
        return 0
    fi
    _model="$(pick_model "$_models")"

    _save_url="$(engine_url_for_save "$_url")"
    env_set ENGINE_BASE_URL "$_save_url" "$_envf"
    [ -n "$_model" ] && env_set ENGINE_MODEL "$_model" "$_envf"
    # Only write a non-empty key: a blank prompt (e.g. pressing Enter on a re-run)
    # means "keep what's there", not "wipe the existing ENGINE_API_KEY". (env_set
    # chmod 600's the file, so no separate chmod is needed here.)
    [ -n "$_key" ] && env_set ENGINE_API_KEY "$_key" "$_envf"

    # Summarize the STORED config (a blank prompt may have preserved an existing
    # model/key), not just this run's input.
    _stored_model="$(env_get ENGINE_MODEL "$_envf")"
    _masked="(none)"
    [ -n "$(env_get ENGINE_API_KEY "$_envf")" ] && _masked="****"
    printf '  Using LLM: url=%s model=%s key=%s\n' "$_save_url" "${_stored_model:-<unset>}" "$_masked"
}
