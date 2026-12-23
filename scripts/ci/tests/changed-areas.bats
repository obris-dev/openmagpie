#!/usr/bin/env bats
# scripts/ci/changed-areas.sh: which areas a change touches.
# Run: make local-selfhost-test

AREAS="$BATS_TEST_DIRNAME/../changed-areas.sh"

# The areas touched by one changed path, as "area=value ..." on one line.
touched() {
    printf '%s\n' "$1" | sh "$AREAS" - core cli web selfhost core-image email-image web-image install 2>/dev/null | tr '\n' ' '
}

@test "a core change runs core's tests, builds core, and runs the install" {
    run touched apps/core/feeds/models.py
    [ "$output" = "core=true cli=false web=false selfhost=false core-image=true email-image=false web-image=false install=true " ]
}

@test "a CLI change runs only the CLI's tests" {
    run touched apps/cli/src/openmagpie/main.py
    [ "$output" = "core=false cli=true web=false selfhost=false core-image=false email-image=false web-image=false install=false " ]
}

@test "the web app builds its image and runs the install; email-render builds alone" {
    run touched web/apps/app/src/page.tsx
    [[ "$output" == *"web=true"*"web-image=true"*"install=true"* ]]
    [[ "$output" == *"email-image=false"* ]]
    run touched web/apps/email-render/emails/digest.tsx
    [[ "$output" == *"email-image=true"*"web-image=false install=false "* ]]
}

@test "the install's own files run its tests and the install, and build nothing" {
    for f in selfhost/lib/run.sh scripts/install.sh scripts/quickstart/_lib.sh; do
        run touched "$f"
        [ "$output" = "core=false cli=false web=false selfhost=true core-image=false email-image=false web-image=false install=true " ]
    done
}

@test "the lock touches every test area and the core image" {
    run touched uv.lock
    [ "$output" = "core=true cli=true web=true selfhost=true core-image=true email-image=false web-image=false install=true " ]
}

@test "the rules themselves touch every area" {
    run touched scripts/ci/changed-areas.sh
    [ "$output" = "core=true cli=true web=true selfhost=true core-image=true email-image=true web-image=true install=true " ]
}

@test "docs touch nothing" {
    run touched README.md
    [ "$output" = "core=false cli=false web=false selfhost=false core-image=false email-image=false web-image=false install=false " ]
}

@test "all touches every area named" {
    run sh "$AREAS" all core install
    [ "$status" -eq 0 ]
    [ "$output" = $'core=true\ninstall=true' ]
}

@test "an area it doesn't know is an error" {
    run sh "$AREAS" all core instal
    [ "$status" -eq 2 ]
    [[ "$output" == *"no area named 'instal'"* ]]
}

@test "a rename counts on both sides" {
    repo="$BATS_TEST_TMPDIR/repo"
    git init -q "$repo"
    cd "$repo"
    mkdir -p selfhost docs
    echo x > selfhost/x.sh
    git add -A
    git -c user.name=t -c user.email=t@example.com commit -qm a
    git mv selfhost/x.sh docs/x.sh
    git -c user.name=t -c user.email=t@example.com commit -qm b
    run sh "$AREAS" HEAD^..HEAD install
    [ "$status" -eq 0 ]
    [[ "$output" == *"install=true"* ]]
}
