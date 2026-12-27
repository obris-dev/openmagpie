#!/bin/sh
#
# magpie-admin: The releases: which exist, which is the newest, and which is newer
# than this install (the versions command).
#
# Sourced (not run) by magpie-admin.sh: only function definitions. Uses the
# output helpers.
#
# POSIX sh (shellcheck -s sh in pre-commit + CI).

# 0 when version $1 is older than $2 (both vX.Y.Z); 1 otherwise, or when
# either isn't a release version (a test build's tag). Equal isn't older.
# scripts/install.sh has the same check.
older_than() {
    printf '%s\n%s\n' "$1" "$2" | grep -Eqv '^v[0-9]+\.[0-9]+\.[0-9]+$' && return 1
    [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "${1#v}" "${2#v}" | sort -t. -k1,1n -k2,2n -k3,3n | head -n1)" = "${1#v}" ]
}

# The stable releases in GitHub's releases JSON on stdin, oldest first, one
# per line, or nothing: vX.Y.Z only (prereleases and the CLI's cli-v* tags
# left out), sorted by number.
pick_stable() {
    grep -oE '"tag_name"[[:space:]]*:[[:space:]]*"[^"]+"' \
        | sed -E 's/.*"([^"]+)"$/\1/' \
        | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' \
        | sed 's/^v//' | sort -t. -k1,1n -k2,2n -k3,3n | sed 's/^/v/' || true
}

# The stable releases, oldest first, one per line, or nothing.
stable_releases() {
    curl -fsSL "https://api.github.com/repos/$REPO_SLUG/releases?per_page=100" 2>/dev/null | pick_stable
}

# The newest stable release, or nothing (scripts/install.sh's
# resolve_version picks it the same way).
latest_release() {
    stable_releases | tail -n1
}

# 0 when release $1 is newer than this install's version $2. A prerelease
# (v0.20.0-alpha.2) is older than its own release (v0.20.0). A version that
# isn't a release (a test build's tag) can't be compared: 1.
newer_than() {
    case "$2" in
        v[0-9]*.[0-9]*.[0-9]*-*)
            _base="${2%%-*}"
            [ "$1" = "$_base" ] || older_than "$_base" "$1"
            ;;
        *) older_than "$2" "$1" ;;
    esac
}

# This install's version, and the stable releases newer than it. Never the
# prereleases: those are for whoever names one (the releases page lists them).
cmd_versions() {
    require_install
    _current="$(env_get OPENMAGPIE_VERSION .env)"
    _releases="$(stable_releases)"
    _newest="$(printf '%s\n' "$_releases" | tail -n1)"
    printf '\n  %-14s %s\n' "this install" "${_current:-unknown}"
    if [ -z "$_newest" ]; then
        printf '  %-14s %s\n' "newest" "couldn't look it up (no network, or GitHub's rate limit)"
    else
        _newer="$(printf '%s\n' "$_releases" | while IFS= read -r _v; do
            if [ -n "$_v" ] && newer_than "$_v" "$_current"; then printf '%s ' "$_v"; fi
        done)"
        if [ -n "$_newer" ]; then
            printf '  %-14s %s\n' "newest" "$_newest     upgrade with: magpie-admin upgrade"
            # One newer release is the newest, already named above.
            # shellcheck disable=SC2086 # the list splits into its releases
            set -- $_newer
            [ $# -lt 2 ] || printf '  %-14s %s\n' "newer" "$_newer"
        elif [ "$_current" = "$_newest" ]; then
            printf '  %-14s %s\n' "newest" "$_newest     this install is on the newest release"
        elif printf '%s' "$_current" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+'; then
            # A release, none newer, not the newest: ahead of it (a prerelease
            # of what comes next).
            printf '  %-14s %s\n' "newest" "$_newest     this install is ahead of it"
        else
            printf '  %-14s %s\n' "newest" "$_newest"
        fi
    fi
    printf '  %-14s %s\n\n' "all releases" "https://github.com/$REPO_SLUG/releases"
}
