#!/bin/sh
#
# magpie-admin: Ports. Caddy publishes an HTTP and an HTTPS port. Before it starts,
# they must be free, or already its own. A busy one stops it there, saying
# which and the two ways on (other ports, or stopping what has them).
# Nothing moves a port by itself.
#
# Sourced (not run) by magpie-admin.sh: only function definitions. Uses the
# output helpers, env_get (lib/_lib.sh) and run.sh's install_finished.
#
# POSIX sh (shellcheck -s sh in pre-commit + CI).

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
