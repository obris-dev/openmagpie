#!/bin/sh
#
# Upgrade an existing OpenMagpie install to a newer release. Advances THIS
# checkout to the latest published product release tag (v<x.y.z>) - or to
# OPENMAGPIE_BRANCH if set (e.g. =main for the bleeding edge) - then rebuilds the
# stack, applies DB migrations, and refreshes the `magpie` CLI.
#
# DATA IS PRESERVED: the rebuild keeps the Postgres volume, migrations are
# additive, and this NEVER re-seeds. It's a lifecycle command, distinct from the
# quickstart (first-time setup) - run it from your checkout:
#   ./scripts/upgrade.sh            (or:  make upgrade)
#
# POSIX sh, like the rest of scripts/ (shellcheck -s sh in pre-commit + CI).
set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# _lib.sh gives us manage() (run a Django command in the core container). It's a
# generic helper lib despite living under quickstart/; sourcing it here doesn't
# make upgrade part of the quickstart.
# shellcheck source=/dev/null
. ./scripts/quickstart/_lib.sh

# Small print helpers (bootstrap.sh has its own copies; it runs pre-clone and
# can't source anything, so a shared lib isn't reachable there).
if [ -t 1 ]; then RED="$(printf '\033[0;31m')"; NC="$(printf '\033[0m')"; else RED=''; NC=''; fi
info() { printf '%s\n' "  $1"; }
fail() { printf '\n%s\n\n' "  ${RED}x $1${NC}" >&2; exit 1; }

# From 0.20.0 a release also ships as a self-hosted install: published images
# in their own folder, opened at this machine's address. Offered to a git
# install at a release tag (the images exist for tags, not branches), on a
# terminal; it installs alongside, then moves this one's database, key and
# settings in (magpie-admin import), leaving this checkout stopped and as it
# was. Also offered when already up to date: the upgrade that brings this
# runs the previous version of this script (the shell keeps reading the file
# it started), so the next `make upgrade` is where it's first seen.
offer_selfhost() {
    [ -f selfhost/magpie-admin.sh ] && [ -t 1 ] && [ -r /dev/tty ] || return 0
    # A release (images are published for those, not for -rc tags or branches).
    printf '%s' "${target:-}" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+$' || return 0
    printf '\n%s\n' "  This is a development install (a git checkout, the dev stack, reached at localhost)."
    printf '%s\n' "  Move it to the self-hosted install, opened at this machine's address? Its data, key and"
    printf '%s' "  settings come along; this checkout is stopped, not changed. [y/N] "
    IFS= read -r _move < /dev/tty || _move=""
    case "$_move" in
        y | Y | yes)
            # The upgrade is done either way: a move that stops says why
            # above, and this checkout is as it was.
            # install.sh asks where (never into a checkout).
            OPENMAGPIE_SOURCE="$ROOT" OPENMAGPIE_VERSION="$target" \
                OPENMAGPIE_IMPORT_FROM="$ROOT" sh ./scripts/install.sh \
                || info "The move stopped (above says why). This checkout's data is as it was; if it was stopped, docker compose up -d and make up-jobs here bring it back. To try again: OPENMAGPIE_IMPORT_FROM=$ROOT sh $ROOT/scripts/install.sh"
            ;;
        *) info "Kept as is. To move it later: OPENMAGPIE_IMPORT_FROM=$ROOT sh $ROOT/scripts/install.sh" ;;
    esac
}

# Settings a release requires that this .env lacks, added before anything else:
# the upgrade INTO such a release ran the older script, which couldn't add
# them, so core stopped at boot; this run repairs that, even with the code
# already current (below).
refuse_while_rotating || exit 1
env_was_missing=0
if env_missing; then env_was_missing=1; fi
ensure_env

command -v git >/dev/null 2>&1 || fail "git is required to upgrade."
command -v docker >/dev/null 2>&1 || fail "Docker is required to upgrade."
[ -d .git ] || fail "Not a git checkout. Upgrade advances the repo the quickstart cloned; run this from that directory."

# Refuse to clobber local edits to TRACKED files - a checkout would fail or lose
# them. Untracked files (apps/core/.env, your data) are left untouched.
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    fail "You have uncommitted changes to tracked files. Commit or stash them, then re-run."
fi

current_version="$(cat version.txt 2>/dev/null || echo '?')"

info "Fetching releases..."
git fetch --quiet --tags origin || fail "git fetch failed (check your network / remote)."

# Target = OPENMAGPIE_BRANCH if pinned, else the latest STABLE product tag
# (vMAJOR.MINOR.PATCH - excludes the cli-v* track and -rc/-suffix prereleases),
# picked from the now-fetched local tags. Falls back to main. NB: portable numeric
# sort (strip the `v`, sort on the three fields), NOT `sort -V` - `-V` is a GNU/BSD
# extension a bare POSIX sort lacks, and its failure is silent (the pipe's status is
# tail's), which would leave `target` empty and wrongly fall through to `main`.
target="${OPENMAGPIE_BRANCH:-}"
if [ -z "$target" ]; then
    latest="$(git tag --list 'v*' | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | sed 's/^v//' \
        | sort -t. -k1,1n -k2,2n -k3,3n | tail -n1)"
    if [ -n "$latest" ]; then target="v${latest}"; else target="main"; fi
fi

# Resolve the target to a commit and no-op if HEAD is already there. Compare COMMITS,
# not refs: on a branch, `git rev-parse --abbrev-ref HEAD` == the branch name == a
# `main` target, so a name compare would exit before the fast-forward below and the
# OPENMAGPIE_BRANCH=main path would never actually advance.
if git show-ref --verify --quiet "refs/remotes/origin/${target}"; then
    target_sha="$(git rev-parse "origin/${target}")"
else
    target_sha="$(git rev-parse "refs/tags/${target}^{commit}" 2>/dev/null || echo '')"
fi
# Already at the target: done, unless an upgrade stopped partway, then finish
# it (rebuild, migrate, CLI): a setting was just added, core isn't up, or a
# migration hasn't run (core can be up on the new code without them: `make up`
# adds a missing setting too, and nothing but this migrates).
finishing=0
if [ -n "$target_sha" ] && [ "$(git rev-parse HEAD)" = "$target_sha" ]; then
    if [ "$env_was_missing" = 0 ] && core_running && manage migrate --check >/dev/null 2>&1; then
        info "Already up to date (v${current_version}). Nothing to upgrade."
        offer_selfhost
        exit 0
    fi
    info "Already at v${current_version}; finishing the upgrade (rebuild, migrations, CLI)..."
    finishing=1
fi

# A scheduled-job pass may be running INSIDE the core container right now
# (however the operator schedules jobs: the `up-jobs` tickers, `local-tick`, or
# their own cron all exec into it). Recreating the container below SIGKILLs
# such a pass, which strands its job lock for one lease window. Signal those
# passes first so each releases its lock at once and unwinds cleanly (the run
# it was in the middle of is reclaimed by the reaper either way). BEFORE the
# checkout on purpose: the source is bind-mounted into the container, so after
# the checkout `manage` would run the NEW version's code against the OLD venv
# (and `uv run` would first re-sync that venv under the live passes). A
# scheduler can still launch a fresh pass into the old container during the
# build below and that one is killed; the lease bounds that to one window, and
# `make down-jobs` before upgrading (then `up-jobs` after) avoids it entirely.
# Best-effort: a stack that is down, or a version without the command, has
# nothing to stop. No lock clearing after the rebuild on purpose: a scheduler
# may already have started a fresh pass in the new container by then, and a
# blanket clear would free a live lock and let the next tick run alongside it.
info "Stopping in-flight job passes..."
manage stop_due_jobs || info "stop_due_jobs did not run (core not running, or this version lacks it); any pass still in flight is killed by the rebuild and its lock lapses within one lease window. Continuing."

if [ "$finishing" = 0 ]; then
    info "Upgrading v${current_version} -> ${target} ..."
    git checkout --quiet "$target" || fail "git checkout ${target} failed."
    # A tag is an exact commit (nothing to fast-forward); a branch (e.g. main)
    # needs advancing to the fetched remote tip.
    if git show-ref --verify --quiet "refs/remotes/origin/${target}"; then
        git merge --ff-only --quiet "origin/${target}" || fail "Could not fast-forward ${target}; resolve manually."
    fi
fi

# Rebuild from the new source. The named Postgres volume persists across the
# rebuild, so your data survives. --wait blocks until /healthz is green.
info "Rebuilding the stack..."
docker compose up --build -d --wait || fail "The stack didn't come up (see: docker compose logs core-setup core). Fix what it says, then run make upgrade again."

# New migrations + the idempotent OAuth app (mirrors run.sh; --noinput: no stdin).
info "Applying migrations..."
manage migrate --noinput
manage bootstrap_oauth_app || true  # idempotent; keep output visible (parity with run.sh)

# Refresh the `magpie` CLI from the new source (best-effort, like run.sh does).
sh ./scripts/install-local-cli.sh || info "Skipped CLI refresh; the stack is upgraded (re-run scripts/install-local-cli.sh)."

new_version="$(cat version.txt 2>/dev/null || echo '?')"
info "Upgraded to v${new_version}."


offer_selfhost
