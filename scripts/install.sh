#!/bin/sh
#
# OpenMagpie's self-hosted install, runnable straight from a fresh machine:
#
#   curl -fsSL https://openmagpie.ai | sh
#
# Makes a folder for the install, puts the release's install files in it
# (compose.yaml, the Caddyfile, magpie-admin) and hands off to
# `magpie-admin install`, which writes its settings, pulls the published
# images and starts it. No git checkout, nothing built here. Run it again
# on an existing install to upgrade it. To develop OpenMagpie instead, clone
# the repo and run the quickstart (CONTRIBUTING.md).
#
# Env overrides go on the `sh`, not the `curl`:
#   curl -fsSL https://openmagpie.ai | OPENMAGPIE_VERSION=vX.Y.Z sh
#   OPENMAGPIE_DIR      the install's folder (default ~/openmagpie-server; asked on a terminal)
#   OPENMAGPIE_VERSION  the release to install (default: the newest)
#   OPENMAGPIE_SOURCE   copy the install files from this checkout instead of
#                       downloading them (testing an unreleased change)
#   OPENMAGPIE_IMPORT_FROM  after installing, move this git-checkout install
#                       in (magpie-admin import); one found on this machine
#                       is offered on a terminal
#
# POSIX sh, no bashisms (shellcheck -s sh in CI).
set -eu

REPO_SLUG="obris-dev/openmagpie"
RELEASES_URL="https://github.com/$REPO_SLUG/releases"
OPENMAGPIE_DIR="${OPENMAGPIE_DIR:-}"
OPENMAGPIE_VERSION="${OPENMAGPIE_VERSION:-}"
# A version someone named, before resolve_version picks the newest (said
# apart in the one refusal that differs).
PINNED_VERSION="$OPENMAGPIE_VERSION"

if [ -t 1 ]; then
    BOLD=$(printf '\033[1m'); RED=$(printf '\033[0;31m'); NC=$(printf '\033[0m')
else
    BOLD=''; RED=''; NC=''
fi
info() { printf '%s\n' "  $1"; }
fail() { printf '\n%s\n\n' "  ${RED}x $1${NC}" >&2; exit 1; }
interactive() { [ -t 1 ] && [ -r /dev/tty ]; }

resolve_dir() {
    _default="$HOME/openmagpie-server"
    if [ -z "$OPENMAGPIE_DIR" ]; then
        if interactive; then
            printf '  Install into [%s]: ' "$_default" > /dev/tty
            IFS= read -r _reply < /dev/tty || _reply=""
            OPENMAGPIE_DIR="${_reply:-$_default}"
        else
            OPENMAGPIE_DIR="$_default"
        fi
    fi
    # shellcheck disable=SC2088  # the quoted tilde is the literal matched
    case "$OPENMAGPIE_DIR" in "~/"*) OPENMAGPIE_DIR="$HOME/${OPENMAGPIE_DIR#"~/"}" ;; esac
    case "$OPENMAGPIE_DIR" in /*) ;; *) OPENMAGPIE_DIR="$(pwd)/$OPENMAGPIE_DIR" ;; esac
}

# The newest stable release: the highest vX.Y.Z by number (so a patch to an
# older line published later doesn't win), prereleases (-alpha, -rc) and the
# CLI's cli-v* tags left out by the anchor. A numeric sort on the three
# fields, as scripts/upgrade.sh does (sort -V isn't POSIX). magpie-admin's
# latest_release reads the same list the same way.
resolve_version() {
    [ -n "$OPENMAGPIE_VERSION" ] && return 0
    _newest="$(curl -fsSL "https://api.github.com/repos/$REPO_SLUG/releases?per_page=100" 2>/dev/null \
        | grep -oE '"tag_name"[[:space:]]*:[[:space:]]*"[^"]+"' \
        | sed -E 's/.*"([^"]+)"$/\1/' \
        | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' \
        | sed 's/^v//' | sort -t. -k1,1n -k2,2n -k3,3n | tail -n1 || true)"
    [ -z "$_newest" ] || OPENMAGPIE_VERSION="v$_newest"
    [ -n "$OPENMAGPIE_VERSION" ] \
        || fail "Couldn't look up the newest release. Name one from $RELEASES_URL: curl -fsSL https://openmagpie.ai | OPENMAGPIE_VERSION=vX.Y.Z sh"
}

# The first release with the self-hosted install; one before it installs as
# a git checkout (the quickstart).
FIRST_SELFHOST_RELEASE="v0.20.0"

# 0 when version $1 is older than $2 (both vX.Y.Z); 1 otherwise, or when
# either isn't a release version (a test build's tag). Equal isn't older.
# magpie-admin has the same check.
older_than() {
    printf '%s\n%s\n' "$1" "$2" | grep -Eqv '^v[0-9]+\.[0-9]+\.[0-9]+$' && return 1
    [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "${1#v}" "${2#v}" | sort -t. -k1,1n -k2,2n -k3,3n | head -n1)" = "${1#v}" ]
}

predates_selfhost() {
    older_than "$1" "$FIRST_SELFHOST_RELEASE"
}

# A release before 0.20.0 installs the way it shipped: that release's
# quickstart (bootstrap.sh), exactly as the one-liner ran it, choosing its
# folder and updating a checkout already there its own way, with only what
# the user set (OPENMAGPIE_DIR, OPENMAGPIE_BRANCH, SKIP_DATA_SEED, ...).
# `make upgrade` later offers to move that checkout to this install.
install_quickstart() {
    _boot="$(mktemp)"
    curl -fsSL "https://raw.githubusercontent.com/$REPO_SLUG/$OPENMAGPIE_VERSION/scripts/quickstart/bootstrap.sh" -o "$_boot" \
        || fail "Couldn't get the quickstart for $OPENMAGPIE_VERSION: check the network and run this again."
    OPENMAGPIE_BRANCH="${OPENMAGPIE_BRANCH:-$OPENMAGPIE_VERSION}" exec sh "$_boot"
}

# magpie-admin for this version, which fetches the rest itself: downloaded
# beside any left by a cut-off install and moved over it only once whole.
fetch_admin() {
    mkdir -p "$OPENMAGPIE_DIR"
    _admin="$OPENMAGPIE_DIR/magpie-admin.sh"
    if [ -n "${OPENMAGPIE_SOURCE:-}" ]; then
        cp "$OPENMAGPIE_SOURCE/selfhost/magpie-admin.sh" "$_admin.new" || fail "Couldn't copy magpie-admin from $OPENMAGPIE_SOURCE."
    elif ! curl -fsSL "https://raw.githubusercontent.com/$REPO_SLUG/$OPENMAGPIE_VERSION/selfhost/magpie-admin.sh" -o "$_admin.new"; then
        rm -f "$_admin.new"
        fail "Couldn't download the installer for $OPENMAGPIE_VERSION. Check the network and try again."
    fi
    mv "$_admin.new" "$_admin"
}

# The self-hosted install runs on Docker: checked before anything's
# downloaded. (A git-checkout fallback checks its own prerequisites.)
require_docker() {
    command -v docker >/dev/null 2>&1 || fail "Docker is required: https://docs.docker.com/engine/install/"
    docker compose version >/dev/null 2>&1 || fail "Docker Compose v2 is required (the 'docker compose' command)."
    docker info >/dev/null 2>&1 || fail "Docker isn't running (or this user can't reach it): start it, then run this again."
    # The images are published for these (scripts/ci/image-platforms.sh).
    _arch="$(docker version --format '{{.Server.Arch}}' 2>/dev/null || true)"
    case "$_arch" in
        amd64 | arm64) ;;
        "") fail "Docker didn't say which architecture it runs: OpenMagpie runs on amd64 and arm64." ;;
        *) fail "OpenMagpie runs on amd64 and arm64, and this Docker runs $_arch." ;;
    esac
}

# OpenMagpie git checkouts on this machine that have run their dev stack,
# so hold data to bring in: the folders Docker Compose labels their
# containers with, wherever they were cloned. One per line.
find_checkouts() {
    docker ps -a --filter label=com.docker.compose.service=core \
        --format '{{.Label "com.docker.compose.project.working_dir"}}' 2>/dev/null | sort -u \
        | while IFS= read -r _d; do
            if [ -n "$_d" ] && [ -f "$_d/docker-compose.yml" ] && [ -f "$_d/apps/core/.env" ] \
                && [ -d "$_d/packages/openmagpie-schema" ]; then
                printf '%s\n' "$_d"
            fi
        done
}

# A fresh install on a machine that already runs OpenMagpie as a git
# checkout: offer to bring that one's data in (magpie-admin import, run by
# install once it's up). Asked on a terminal; otherwise said how.
offer_import() {
    [ -z "${OPENMAGPIE_IMPORT_FROM:-}" ] || return 0
    _found="$(find_checkouts)"
    [ -n "$_found" ] || return 0
    if [ "$(printf '%s\n' "$_found" | wc -l | tr -d ' ')" != 1 ]; then
        printf '\n'
        info "Found OpenMagpie (git checkouts) at:"
        printf '%s\n' "$_found" | sed 's/^/      /'
        info "To move one in, before you make an account: magpie-admin import \"<folder>\""
        return 0
    fi
    printf '\n'
    info "Found OpenMagpie at $_found (a git checkout)."
    if ! interactive; then
        info "To move it into this install: curl -fsSL https://openmagpie.ai | OPENMAGPIE_IMPORT_FROM=\"$_found\" sh"
        return 0
    fi
    printf '%s' "  Move it here, with its data, upgraded to $OPENMAGPIE_VERSION? The checkout is left as it was. [Y/n] " > /dev/tty
    IFS= read -r _yes < /dev/tty || _yes=""
    case "$_yes" in
        "" | y | Y | yes | Yes)
            OPENMAGPIE_IMPORT_FROM="$_found"
            export OPENMAGPIE_IMPORT_FROM
            info "It moves in once this install is up."
            ;;
        *) info "To move it in later, before you make an account: magpie-admin import \"$_found\"" ;;
    esac
}

main() {
    command -v curl >/dev/null 2>&1 || fail "curl is required."
    resolve_version
    # A release before the self-hosted install (the newest today, or one
    # named): its quickstart, untouched (nothing here picks its folder),
    # unless the folder named, or the default one, already holds a
    # self-hosted install, which is never moved back to before it existed.
    if predates_selfhost "$OPENMAGPIE_VERSION"; then
        _here="${OPENMAGPIE_DIR:-$HOME/openmagpie-server}"
        if [ -f "$_here/magpie-admin.sh" ] && [ -f "$_here/compose.yaml" ]; then
            [ -n "$PINNED_VERSION" ] \
                && fail "Your install at $_here runs a newer release than $OPENMAGPIE_VERSION, and an install can't be downgraded."
            _runs="$(sed -n 's/^OPENMAGPIE_VERSION=//p' "$_here/.env" 2>/dev/null | tail -n1)"
            info "Your install at $_here is up to date (it runs ${_runs:-a newer release}; the newest release is $OPENMAGPIE_VERSION)."
            exit 0
        fi
        install_quickstart
    fi
    printf '\n%s\n' "${BOLD}OpenMagpie, self-hosted${NC}"
    info "https://openmagpie.ai"
    resolve_dir
    # A git checkout (the quickstart's dev install) is never an install folder.
    if [ -e "$OPENMAGPIE_DIR/.git" ]; then
        fail "$OPENMAGPIE_DIR is a git checkout. To install beside it, with its data: curl -fsSL https://openmagpie.ai | OPENMAGPIE_IMPORT_FROM=\"$OPENMAGPIE_DIR\" sh"
    fi
    # An install: its magpie-admin, and a .env that names its version. One
    # that stopped before that (its files, no finished .env) is picked up
    # where it stopped, by install, which keeps any .env it wrote.
    _resume=0
    # It upgrades itself: its own magpie-admin gets the new version's
    # files whole, then hands over to the new one to finish.
    if [ -f "$OPENMAGPIE_DIR/magpie-admin.sh" ] && grep -q '^OPENMAGPIE_VERSION=.' "$OPENMAGPIE_DIR/.env" 2>/dev/null; then
        require_docker
        info "Upgrading the install at $OPENMAGPIE_DIR to $OPENMAGPIE_VERSION"
        exec sh "$OPENMAGPIE_DIR/magpie-admin.sh" upgrade "$OPENMAGPIE_VERSION"
    fi
    if [ -f "$OPENMAGPIE_DIR/magpie-admin.sh" ]; then
        _resume=1
    elif [ -d "$OPENMAGPIE_DIR" ] && [ -n "$(ls -A "$OPENMAGPIE_DIR" 2>/dev/null)" ]; then
        fail "$OPENMAGPIE_DIR has other files in it. Pick an empty folder: curl -fsSL https://openmagpie.ai | OPENMAGPIE_DIR=~/somewhere sh"
    fi
    require_docker
    offer_import
    if [ "$_resume" = 1 ]; then
        info "Picking up the install at $OPENMAGPIE_DIR where it stopped ($OPENMAGPIE_VERSION)"
    else
        info "Installing $OPENMAGPIE_VERSION into $OPENMAGPIE_DIR"
    fi
    fetch_admin
    (
        cd "$OPENMAGPIE_DIR"
        # magpie-admin fetches the rest of the install files for this version.
        sh ./magpie-admin.sh fetch "$OPENMAGPIE_VERSION"
    )
    exec sh "$OPENMAGPIE_DIR/magpie-admin.sh" install "$OPENMAGPIE_VERSION"
}

# A function, so `curl | sh` reads the whole script before running any of it.
main "$@"
