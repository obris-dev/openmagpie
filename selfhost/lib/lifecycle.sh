#!/bin/sh
#
# magpie-admin: Installing and upgrading: the install, upgrade and finish-upgrade
# commands.
#
# Sourced (not run) by magpie-admin.sh: only function definitions. Uses
# HERE, the fetching helpers, run.sh's helpers, ports.sh's check_ports and
# data.sh's backups.
#
# POSIX sh (shellcheck -s sh in pre-commit + CI).

# Version $1's core and web images, per compose file $2: pulled, then
# checked present (pull failures aren't fatal on their own: an image built
# on this machine, a test build, is there without a registry).
get_images() {
    OPENMAGPIE_VERSION="$1" docker compose -f "$2" --project-directory "$HERE" pull --quiet --ignore-pull-failures || true
    for _image in core web; do
        docker image inspect "ghcr.io/obris-dev/openmagpie-$_image:$1" >/dev/null 2>&1 || return 1
    done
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

# Telemetry is on unless turned off: said before the install reports itself,
# unless .env's DO_NOT_TRACK turns it off (read as core reads it: any value
# but empty, 0 or false).
telemetry_notice() {
    case "$(env_get DO_NOT_TRACK .env | tr '[:upper:]' '[:lower:]')" in
        '' | 0 | false) ;;
        *) return 0 ;;
    esac
    printf '\n%s\n' "OpenMagpie collects ANONYMOUS usage telemetry (no content, no personal data). Turn it off: magpie-admin set DO_NOT_TRACK=1"
}

# The anonymous usage telemetry's "an install finished" event (nothing when
# telemetry is off). Best-effort and silent: it never stops an install.
report_install() {
    manage emit_install_completed >/dev/null 2>&1 || true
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
}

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
    # Telemetry turned off for the install is kept too, a resumed one included,
    # before anything starts that could send.
    if [ -n "${DO_NOT_TRACK:-}" ]; then env_set DO_NOT_TRACK "$DO_NOT_TRACK" .env || fail "Couldn't write .env."; fi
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
        || fail "No OpenMagpie images for $_version (is it a release from 0.20.0 on, and can this machine reach ghcr.io? A new release's images follow it by a few minutes)."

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
    telemetry_notice
    where_to_go new
    report_install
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
        fail "Couldn't get $_to's images (can this machine reach ghcr.io? A new release's images follow it by a few minutes): nothing changed."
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
# now finish and let go of their locks, then it starts at $1. The version is
# written first, so an upgrade cut off here still starts this version's
# compose file on this version's images.
cmd_finish_upgrade() {
    require_docker
    load_lib
    env_set OPENMAGPIE_VERSION "$1" .env || fail "Couldn't write .env."
    stop_jobs core cron || true
    check_ports
    docker compose up -d --wait --remove-orphans || fail "It didn't start: magpie-admin logs setup core web caddy says why."
    ok "Upgraded to $1 (setup applied any new migrations)"
    where_to_go existing
}
