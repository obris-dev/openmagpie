#!/bin/sh
#
# magpie-admin: Settings: the settings, set and unset commands, and the rules for
# what they write to .env.
#
# Sourced (not run) by magpie-admin.sh: only function definitions. Uses the
# output helpers, env_get and env_set (lib/_lib.sh), ports.sh's port checks
# and run.sh's cmd_start.
#
# POSIX sh (shellcheck -s sh in pre-commit + CI).

# Remove setting $1 from .env (the default applies): written aside and
# moved in, owner-only, as env_set does.
env_unset() {
    if { grep -v "^$1=" .env || [ $? -eq 1 ]; } > ".env.tmp.$$" && chmod 600 ".env.tmp.$$" && mv ".env.tmp.$$" .env; then
        return 0
    fi
    rm -f ".env.tmp.$$"
    return 1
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

# Settings set and unset don't change: other commands own them.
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

# The settings read once, to give the first account its LLM connection;
# after that each account keeps its own in Settings.
seed_only() {
    case "$1" in ENGINE_BASE_URL | ENGINE_API_KEY | ENGINE_MODEL | ENGINE_REASONING_EFFORT) return 0 ;; esac
    return 1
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
        if seed_only "$_key"; then
            info "$_key only sets the LLM the first account starts with. To change an account's LLM, use Settings › LLM › Connections."
        fi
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
