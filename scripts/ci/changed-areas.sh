#!/bin/sh
# Which areas of the repo a change touches: the one place the path rules live.
# test.yml (which tests run), selfhost.yml (whether the install runs) and
# images.yml (which images build) all decide from it.
#
#   sh scripts/ci/changed-areas.sh <range> <area>...
#
# <range> is a git range (origin/main...HEAD), `all` (every area counts as
# touched), or `-` (the changed paths on stdin, one per line). It prints
# <area>=true or <area>=false for each area named, and the changed paths on
# stderr. A rename counts on both sides. An area it doesn't know is an error.
#
# POSIX sh (shellcheck -s sh in pre-commit + CI).
set -eu

# The paths, as extended regexes, each anchored at the repo root.
THIS='scripts/ci/changed-areas\.sh$'
TESTS_SHARED='packages/openmagpie-schema/|uv\.lock$|pyproject\.toml$|\.github/workflows/(ci|test)\.yml$'
SELFHOST='selfhost/|scripts/(install|upgrade|rotate-secrets-key)\.sh$|scripts/quickstart/_(lib|engine)\.sh$'
# An image's areas are the files that change what's built, narrower than its
# Docker build context: core's copies the whole repo, but only openmagpie-core
# runs in it, and a CLI change that matters there moves uv.lock. email-render
# uses no web/packages, so they aren't its input.
IMAGES_SHARED='version\.txt$|scripts/ci/image-platforms\.sh$|\.github/workflows/images\.yml$'
CORE_IMAGE='apps/core/|packages/|pyproject\.toml$|uv\.lock$|\.python-version$|\.dockerignore$'
WEB_BUILD='web/pnpm-lock\.yaml$|web/pnpm-workspace\.yaml$|web/package\.json$|web/\.dockerignore$'
EMAIL_IMAGE="web/apps/email-render/|$WEB_BUILD"
WEB_IMAGE="web/apps/app/|web/packages/|$WEB_BUILD"

# Every area, and what touches it. A change to this file touches them all.
rule() {
    case "$1" in
        core) echo "$TESTS_SHARED|apps/core/|tools/" ;;
        cli) echo "$TESTS_SHARED|apps/cli/" ;;
        web) echo "$TESTS_SHARED|web/" ;;
        # magpie-admin's bats tests, and these scripts' own.
        selfhost) echo "$TESTS_SHARED|$SELFHOST|scripts/ci/" ;;
        core-image) echo "$IMAGES_SHARED|$CORE_IMAGE" ;;
        email-image) echo "$IMAGES_SHARED|$EMAIL_IMAGE" ;;
        web-image) echo "$IMAGES_SHARED|$WEB_IMAGE" ;;
        # The install runs the core and web images.
        install) echo "$SELFHOST|$CORE_IMAGE|$WEB_IMAGE|version\\.txt\$|\\.github/workflows/selfhost\\.yml\$" ;;
        *) return 1 ;;
    esac
}

[ "$#" -ge 2 ] || { echo "Usage: $0 <range | all | -> <area>..." >&2; exit 2; }
_range="$1"
shift
for _area in "$@"; do
    rule "$_area" >/dev/null || { echo "$0: no area named '$_area'" >&2; exit 2; }
done

case "$_range" in
    all) _files="" ;;
    -) _files="$(cat)" ;;
    *) _files="$(git diff --no-renames --name-only "$_range")" ;;
esac
[ "$_range" = all ] || printf 'Changed:\n%s\n' "$_files" >&2

for _area in "$@"; do
    if [ "$_range" = all ] || printf '%s\n' "$_files" | grep -Eq "^($(rule "$_area")|$THIS)"; then
        echo "$_area=true"
    else
        echo "$_area=false"
    fi
done
