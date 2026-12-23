#!/bin/sh
# The architectures every published image is built for, and the check that
# an image has each of them. images.yml and release-images.yml call it; the
# build matrices in images.yml and selfhost.yml list the same architectures.
#
#   sh scripts/ci/image-platforms.sh list          one platform per line
#   sh scripts/ci/image-platforms.sh check <ref>   exit 0 when <ref> has an
#                                                  image for each, else name
#                                                  what's missing on stderr
#
# POSIX sh (shellcheck -s sh in pre-commit + CI).
set -eu

PLATFORMS="linux/amd64 linux/arm64"

case "${1:-}" in
    list)
        for _p in $PLATFORMS; do echo "$_p"; done
        ;;
    check)
        [ -n "${2:-}" ] || { echo "Name the image: $0 check <image-ref>" >&2; exit 2; }
        _out="$(docker buildx imagetools inspect "$2")" || { echo "$2 doesn't exist" >&2; exit 1; }
        for _p in $PLATFORMS; do
            # An arm image can carry a variant (linux/arm64/v8).
            printf '%s\n' "$_out" | grep -Eq "Platform: +${_p}(/v[0-9]+)?\$" \
                || { echo "$2 has no $_p image" >&2; exit 1; }
        done
        ;;
    *)
        echo "Usage: $0 list | check <image-ref>" >&2
        exit 2
        ;;
esac
