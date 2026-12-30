#!/usr/bin/env bats
# Installs and upgrades end to end, without Docker or the network: each
# version's own magpie-admin and the one-liner (scripts/install.sh), from the
# versions installs run today to this one, and from this one to a next release
# that adds a file; and what a new install reports and keeps. A stand-in curl serves each version's files from git as
# GitHub would at its tag; a stand-in docker says yes to everything.
# Needs the repo's history (the earlier versions are read from git).
# Run: make local-selfhost-test

ROOT="$(cd "$BATS_TEST_DIRNAME/../.." && pwd)"
# Versions installs run today, by their tag or commit.
ALPHA2_REF=v0.20.0-alpha.2
PR268_REF=69f67959

setup() {
    REL="$BATS_TEST_TMPDIR/releases"
    D="$BATS_TEST_TMPDIR/openmagpie-server"
    BIN="$BATS_TEST_TMPDIR/bin"
    mkdir -p "$REL" "$BIN" "$BATS_TEST_TMPDIR/home"
    export HOME="$BATS_TEST_TMPDIR/home"
    export FAKE_RELEASES="$REL"
    export FAKE_DOCKER_LOG="$BATS_TEST_TMPDIR/docker.log"
    unset OPENMAGPIE_VERSION OPENMAGPIE_SOURCE OPENMAGPIE_DIR OPENMAGPIE_IMPORT_FROM
    export PATH="$BIN:$PATH"

    cat > "$BIN/curl" <<'EOF'
#!/bin/sh
# GitHub, from $FAKE_RELEASES/<tag>/<path>: a missing file is an HTTP error.
out=""; url=""
while [ $# -gt 0 ]; do
    case "$1" in
        -o) out="$2"; shift 2 ;;
        -w | -H | -d | -m | -A) shift 2 ;;
        -*) shift ;;
        *) url="$1"; shift ;;
    esac
done
case "$url" in
    https://raw.githubusercontent.com/obris-dev/openmagpie/*)
        rest="${url#https://raw.githubusercontent.com/obris-dev/openmagpie/}"
        file="$FAKE_RELEASES/${rest%%/*}/${rest#*/}"
        [ -f "$file" ] || exit 22
        if [ -n "$out" ]; then cp "$file" "$out"; else cat "$file"; fi
        ;;
    https://api.github.com/*) printf '[]' ;;
    *) exit 7 ;;
esac
EOF
    cat > "$BIN/docker" <<'EOF'
#!/bin/sh
# Every call succeeds; a database dump comes out non-empty, and the daemon
# is amd64.
printf '%s\n' "$*" >> "$FAKE_DOCKER_LOG"
case "$*" in *pg_dump*) printf 'dump' ;; *Server.Arch*) echo amd64 ;; esac
exit 0
EOF
    chmod +x "$BIN/curl" "$BIN/docker"
}

# Release $1: the repo at git ref $2, or this working tree when $2 is "here".
release() {
    mkdir -p "$REL/$1"
    if [ "$2" = here ]; then
        cp -R "$ROOT/selfhost" "$ROOT/scripts" "$REL/$1/"
    else
        git -C "$ROOT" archive "$2" selfhost scripts | tar -x -C "$REL/$1"
    fi
}

# A finished install of release $1, made by that release's own magpie-admin.
installed_at() {
    mkdir -p "$D"
    cp "$REL/$1/selfhost/magpie-admin.sh" "$D/"
    (cd "$D" && sh ./magpie-admin.sh fetch "$1")
    printf 'OPENMAGPIE_VERSION=%s\nSECRETS_ENCRYPTION_KEY=test-key\n' "$1" > "$D/.env"
}

# Every file release $1's files.txt lists is in the install, as that release has it.
has_release_files() {
    while read -r from to _rest || [ -n "$from" ]; do
        case "$from" in '' | '#'*) continue ;; esac
        cmp -s "$REL/$1/$from" "$D/$to" || { echo "not $1's: $to"; return 1; }
    done < "$REL/$1/selfhost/files.txt"
}

version_in_env() {
    sed -n 's/^OPENMAGPIE_VERSION=//p' "$D/.env" | tail -n1
}

# The one-liner, as the newest release ($1) serves it, on the install.
one_liner() {
    OPENMAGPIE_DIR="$D" OPENMAGPIE_VERSION="$1" sh "$REL/$1/scripts/install.sh"
}

# The next release after this one, which adds a lib file.
next_release_with_a_new_file() {
    release v0.21.0 here
    printf 'next_release_marker() { :; }\n' > "$REL/v0.21.0/selfhost/lib/extra.sh"
    printf 'selfhost/lib/extra.sh           lib/extra.sh\n' >> "$REL/v0.21.0/selfhost/files.txt"
    awk '{ print } $0 == "    . ./lib/keys.sh" { print "    . ./lib/extra.sh" }' \
        "$REL/v0.21.0/selfhost/magpie-admin.sh" > "$BATS_TEST_TMPDIR/admin.sh"
    mv "$BATS_TEST_TMPDIR/admin.sh" "$REL/v0.21.0/selfhost/magpie-admin.sh"
    grep -q 'lib/extra.sh' "$REL/v0.21.0/selfhost/magpie-admin.sh"
}

@test "alpha.2's own upgrade, then the next command gets the rest" {
    release "$ALPHA2_REF" "$ALPHA2_REF"
    release v0.20.0 here
    installed_at "$ALPHA2_REF"
    (cd "$D" && sh ./magpie-admin.sh upgrade v0.20.0)
    [ "$(version_in_env)" = v0.20.0 ]
    (cd "$D" && sh ./magpie-admin.sh settings)
    has_release_files v0.20.0
}

@test "alpha.2 upgraded by the one-liner" {
    release "$ALPHA2_REF" "$ALPHA2_REF"
    release v0.20.0 here
    installed_at "$ALPHA2_REF"
    one_liner v0.20.0
    [ "$(version_in_env)" = v0.20.0 ]
    (cd "$D" && sh ./magpie-admin.sh settings)
    has_release_files v0.20.0
}

@test "#268's own upgrade hands over to this version, which gets the rest" {
    release v0.20.0-alpha.3 "$PR268_REF"
    release v0.20.0 here
    installed_at v0.20.0-alpha.3
    (cd "$D" && sh ./magpie-admin.sh upgrade v0.20.0)
    [ "$(version_in_env)" = v0.20.0 ]
    has_release_files v0.20.0
}

@test "#268 upgraded by the one-liner" {
    release v0.20.0-alpha.3 "$PR268_REF"
    release v0.20.0 here
    installed_at v0.20.0-alpha.3
    one_liner v0.20.0
    [ "$(version_in_env)" = v0.20.0 ]
    has_release_files v0.20.0
}

@test "this version's own upgrade to a release that adds a file" {
    release v0.20.0 here
    next_release_with_a_new_file
    installed_at v0.20.0
    (cd "$D" && sh ./magpie-admin.sh upgrade v0.21.0)
    [ "$(version_in_env)" = v0.21.0 ]
    has_release_files v0.21.0
    (cd "$D" && sh ./magpie-admin.sh settings)
}

@test "an upgrade writes the new version before it stops the passes" {
    release v0.20.0 here
    release v0.21.0 here
    installed_at v0.20.0
    # Asked to stop the passes, the stand-in docker notes the version .env has
    # then: an upgrade cut off there still starts the new compose file on the
    # new images.
    cat > "$BIN/docker" <<'EOF2'
#!/bin/sh
printf '%s\n' "$*" >> "$FAKE_DOCKER_LOG"
case "$*" in
    *stop_due_jobs*) sed -n 's/^OPENMAGPIE_VERSION=//p' .env | tail -n1 >> "$FAKE_DOCKER_LOG.versions" ;;
    *pg_dump*) printf 'dump' ;;
    *Server.Arch*) echo amd64 ;;
esac
exit 0
EOF2
    (cd "$D" && sh ./magpie-admin.sh upgrade v0.21.0)
    [ "$(version_in_env)" = v0.21.0 ]
    [ -s "$FAKE_DOCKER_LOG.versions" ]
    [ "$(sort -u "$FAKE_DOCKER_LOG.versions")" = v0.21.0 ]
}

@test "this version upgraded by the one-liner to a release that adds a file" {
    release v0.20.0 here
    next_release_with_a_new_file
    installed_at v0.20.0
    one_liner v0.21.0
    [ "$(version_in_env)" = v0.21.0 ]
    has_release_files v0.21.0
    (cd "$D" && sh ./magpie-admin.sh settings)
}

# A stand-in docker with no volumes yet, as on a machine that never had an install.
docker_without_volumes() {
    cat > "$BIN/docker" <<'EOF2'
#!/bin/sh
printf '%s\n' "$*" >> "$FAKE_DOCKER_LOG"
case "$*" in
    *"volume inspect"*) exit 1 ;;
    *pg_dump*) printf 'dump' ;;
    *Server.Arch*) echo amd64 ;;
esac
exit 0
EOF2
}

@test "a new install reports that it finished, once it's running" {
    release v0.20.0 here
    docker_without_volumes
    run one_liner v0.20.0
    [ "$status" -eq 0 ]
    # Told about telemetry, and where it's running, before it reports.
    printf '%s\n' "$output" | grep -q 'ANONYMOUS usage telemetry'
    [ "$(version_in_env)" = v0.20.0 ]
    [ "$(grep -c 'emit_install_completed' "$FAKE_DOCKER_LOG")" = 1 ]
    up="$(grep -n 'up -d --wait' "$FAKE_DOCKER_LOG" | tail -n1 | cut -d: -f1)"
    sent="$(grep -n 'emit_install_completed' "$FAKE_DOCKER_LOG" | cut -d: -f1)"
    [ "$sent" -gt "$up" ]
}

@test "an install resumed with DO_NOT_TRACK keeps it, so it sends nothing and says nothing of it" {
    release v0.20.0 here
    docker_without_volumes
    # A first run stopped after writing its .env (and its key), before it
    # started anything: the next run keeps that .env.
    installed_at v0.20.0
    printf 'SECRETS_ENCRYPTION_KEY=test-key\n' > "$D/.env"
    DO_NOT_TRACK=1 run one_liner v0.20.0
    [ "$status" -eq 0 ]
    grep -q '^DO_NOT_TRACK=1$' "$D/.env"
    [ "$(version_in_env)" = v0.20.0 ]
    # FAILS (it says it collects what it won't) if the notice ignores DO_NOT_TRACK.
    ! printf '%s\n' "$output" | grep -q 'ANONYMOUS usage telemetry'
}

@test "an upgrade doesn't report an install" {
    release v0.20.0 here
    next_release_with_a_new_file
    installed_at v0.20.0
    (cd "$D" && sh ./magpie-admin.sh upgrade v0.21.0)
    [ "$(version_in_env)" = v0.21.0 ]
    run grep -q 'emit_install_completed' "$FAKE_DOCKER_LOG"
    [ "$status" -eq 1 ]
}

@test "a failed download changes nothing, and running it again finishes" {
    release v0.20.0 here
    next_release_with_a_new_file
    installed_at v0.20.0
    mv "$REL/v0.21.0/selfhost/lib/extra.sh" "$BATS_TEST_TMPDIR/extra.sh"
    run sh -c "cd '$D' && sh ./magpie-admin.sh upgrade v0.21.0"
    [ "$status" -ne 0 ]
    [ "$(version_in_env)" = v0.20.0 ]
    has_release_files v0.20.0
    mv "$BATS_TEST_TMPDIR/extra.sh" "$REL/v0.21.0/selfhost/lib/extra.sh"
    (cd "$D" && sh ./magpie-admin.sh upgrade v0.21.0)
    has_release_files v0.21.0
}

@test "files.txt: extra columns are ignored, and a last line without a newline is read" {
    release v0.20.0 here
    list="$REL/v0.20.0/selfhost/files.txt"
    awk '!/^#/ && NF { print $0 "    sha256:0000" }' "$list" > "$list.new"
    printf 'selfhost/Caddyfile Caddyfile-copy' >> "$list.new"
    mv "$list.new" "$list"
    installed_at v0.20.0
    [ -f "$D/lib/ports.sh" ]
    [ -f "$D/Caddyfile-copy" ]
}

@test "files.txt: a line that writes outside the folder, or over the install's own, is refused" {
    release v0.20.0 here
    list="$REL/v0.20.0/selfhost/files.txt"
    for bad in "selfhost/Caddyfile ../escaped" "selfhost/Caddyfile /tmp/escaped" "selfhost/Caddyfile .env" \
        "selfhost/Caddyfile run/x" "selfhost/Caddyfile backups/x" "../../etc/passwd lib/x" "selfhost/Caddyfile"; do
        cp "$ROOT/selfhost/files.txt" "$list"
        printf '%s\n' "$bad" >> "$list"
        rm -rf "$D" "$BATS_TEST_TMPDIR/escaped"
        mkdir -p "$D"
        cp "$REL/v0.20.0/selfhost/magpie-admin.sh" "$D/"
        run sh -c "cd '$D' && sh ./magpie-admin.sh fetch v0.20.0"
        [ "$status" -ne 0 ] || { echo "allowed: $bad"; return 1; }
        [[ "$output" == *"files.txt line this can't use"* ]]
        [ ! -e "$BATS_TEST_TMPDIR/escaped" ] && [ ! -e "$D/.env" ] && [ ! -e "$D/lib/ports.sh" ]
    done
}

@test "an unknown command says so, without getting any files" {
    release v0.20.0 here
    installed_at v0.20.0
    rm "$D/lib/ports.sh"
    run sh -c "cd '$D' && sh ./magpie-admin.sh stauts"
    [ "$status" -ne 0 ]
    [[ "$output" == *"Unknown command: stauts"* ]]
    [ ! -e "$D/lib/ports.sh" ]
}

@test "a command that only reads lets go of the lock once it has the missing files" {
    command -v flock >/dev/null || skip "flock (Linux) holds the lock open across exec"
    release v0.20.0 here
    installed_at v0.20.0
    rm "$D/lib/ports.sh"
    (cd "$D" && sh ./magpie-admin.sh settings)
    [ -f "$D/lib/ports.sh" ]
    flock -n "$D/run/admin.lock" true
}
