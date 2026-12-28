#!/usr/bin/env bats
# magpie-admin's checks that need no Docker or network: the rules for
# ports, setting names and values, which settings are its own, and which
# releases are newer, and that files.txt matches what magpie-admin loads.
# bats runs them under bash; shellcheck -s sh holds the code to POSIX sh.
# Run: make local-selfhost-test

ROOT="$(cd "$BATS_TEST_DIRNAME/../.." && pwd)"

setup() {
    # The output helpers magpie-admin.sh defines; fail exits as there.
    info() { printf '%s\n' "$1"; }
    fail() { printf '%s\n' "$1" >&2; exit 1; }
    . "$ROOT/selfhost/lib/ports.sh"
    . "$ROOT/selfhost/lib/settings.sh"
    . "$ROOT/selfhost/lib/versions.sh"
}

@test "valid_port allows 1 to 65535" {
    for p in 1 80 443 8080 65535; do
        valid_port "$p"
    done
}

@test "valid_port refuses empty, 0, a leading 0, too big and not a number" {
    for p in "" 0 080 65536 99999 http 8o 80a -1 " 80"; do
        run valid_port "$p"
        [ "$status" -ne 0 ] || { echo "allowed: [$p]"; return 1; }
    done
}

@test "valid_name allows letters, digits and _" {
    for n in ACCOUNTS_SIGNUP ENGINE_BASE_URL a1 _X; do
        run valid_name "$n"
        [ "$status" -eq 0 ]
    done
}

@test "valid_name refuses empty, a leading digit and other characters" {
    for n in "" 1ABC "A-B" "A B" "A=B" 'A$B'; do
        run valid_name "$n"
        [ "$status" -ne 0 ] || { echo "allowed: [$n]"; return 1; }
    done
}

@test "valid_value allows plain values" {
    for v in first http://192.0.2.10:11434/v1 "two words" "a#b" "" magpie.example.com; do
        run valid_value KEY "$v"
        [ "$status" -eq 0 ] || { echo "refused: [$v] $output"; return 1; }
    done
}

@test "valid_value refuses what compose would read differently" {
    nl="$(printf 'a\nb')"
    cr="$(printf 'a\rb')"
    tab="$(printf '\t')"
    for v in "$nl" "$cr" "a${tab}#b" "${tab}a" "a${tab}" 'a$b' "a #b" '"a"' "'a" "a'" " a" "a "; do
        run valid_value KEY "$v"
        [ "$status" -ne 0 ] || { echo "allowed: [$v]"; return 1; }
    done
}

@test "valid_value's refusal names the setting" {
    run valid_value ENGINE_MODEL 'a$b'
    [ "$status" -ne 0 ]
    [[ "$output" == *"ENGINE_MODEL"* ]]
}

@test "refuse_owned refuses the settings the install owns" {
    for n in OPENMAGPIE_VERSION SECRETS_ENCRYPTION_KEY SECRETS_NEW_ENCRYPTION_KEY POSTGRES_PASSWORD COMPOSE_PROJECT_NAME COMPOSE_FILE; do
        run refuse_owned "$n"
        [ "$status" -ne 0 ] || { echo "allowed: $n"; return 1; }
    done
}

@test "seed_only is exactly the LLM settings env.example says the first account starts with" {
    for n in ENGINE_BASE_URL ENGINE_API_KEY ENGINE_MODEL ENGINE_REASONING_EFFORT; do
        seed_only "$n" || { echo "not seed-only: $n"; return 1; }
    done
    for n in ENGINE_MAX_RETRIES ENGINE_MODELS ACCOUNTS_SIGNUP OPENMAGPIE_ADDRESS; do
        run seed_only "$n"
        [ "$status" -ne 0 ] || { echo "seed-only: $n"; return 1; }
    done
    # env.example's first-account section (its comment to the next blank line)
    # holds the same four; another ENGINE_ setting elsewhere in the file is live.
    listed="$(awk '/^# The LLM the first account starts with/{on=1} on && /^$/{exit} on' "$ROOT/selfhost/env.example" \
        | grep -Eo '^#? *[A-Z_]+=' | tr -d '#= ' | sort -u | tr '\n' ' ')"
    [ "$listed" = "ENGINE_API_KEY ENGINE_BASE_URL ENGINE_MODEL ENGINE_REASONING_EFFORT " ] || { echo "env.example: $listed"; return 1; }
}

@test "refuse_owned lets other settings through" {
    for n in ACCOUNTS_SIGNUP OPENMAGPIE_ADDRESS OPENMAGPIE_HTTPS_PORT ENGINE_BASE_URL; do
        run refuse_owned "$n"
        [ "$status" -eq 0 ]
    done
}

@test "is_secret picks out keys, secrets, passwords and tokens" {
    for n in SECRETS_ENCRYPTION_KEY ENGINE_API_KEY POSTGRES_PASSWORD SOME_TOKEN DJANGO_SECRET_KEY; do
        is_secret "$n"
    done
    for n in ACCOUNTS_SIGNUP OPENMAGPIE_ADDRESS ENGINE_MODEL; do
        run is_secret "$n"
        [ "$status" -ne 0 ]
    done
}

@test "older_than compares releases by number" {
    older_than v0.9.0 v0.10.0
    older_than v0.20.0 v0.20.1
    older_than v0.20.9 v1.0.0
    run older_than v0.10.0 v0.9.0
    [ "$status" -ne 0 ]
    run older_than v0.20.0 v0.20.0
    [ "$status" -ne 0 ]
}

@test "older_than can't compare a version that isn't a release" {
    run older_than ci v0.20.0
    [ "$status" -ne 0 ]
    run older_than v0.20.0 local-test
    [ "$status" -ne 0 ]
    run older_than v0.20.0-alpha.2 v0.20.0
    [ "$status" -ne 0 ]
}

@test "newer_than: a release is newer than its own prerelease" {
    newer_than v0.20.0 v0.20.0-alpha.2
    newer_than v0.21.0 v0.20.0-alpha.2
    run newer_than v0.19.0 v0.20.0-alpha.2
    [ "$status" -ne 0 ]
}

@test "newer_than between releases, and not for a test build" {
    newer_than v0.21.0 v0.20.0
    run newer_than v0.20.0 v0.20.0
    [ "$status" -ne 0 ]
    run newer_than v0.21.0 branch-test
    [ "$status" -ne 0 ]
}

@test "pick_stable keeps stable releases only, oldest first by number" {
    json='[
      {"tag_name": "v0.10.0", "prerelease": false},
      {"tag_name":"v0.20.0-alpha.2","prerelease":true},
      {"tag_name": "cli-v0.8.1"},
      {"tag_name": "v0.9.0"},
      {"tag_name" : "v0.13.0"},
      {"tag_name": "v1.0.0-rc.1"},
      {"tag_name": "v0.20.0"}
    ]'
    run pick_stable <<<"$json"
    [ "$status" -eq 0 ]
    [ "$output" = "$(printf 'v0.9.0\nv0.10.0\nv0.13.0\nv0.20.0')" ]
}

@test "pick_stable gives nothing for no releases or a GitHub error" {
    run pick_stable <<<'[]'
    [ "$status" -eq 0 ]
    [ -z "$output" ]
    run pick_stable <<<'{"message":"API rate limit exceeded"}'
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

# cmd_versions with the install, its .env and GitHub's release list stubbed.
versions_with() {
    CURRENT="$1"
    RELEASES="$2"
    REPO_SLUG=obris-dev/openmagpie
    require_install() { :; }
    env_get() { printf '%s\n' "$CURRENT"; }
    stable_releases() { printf '%s\n' $RELEASES; }
    cmd_versions
}

@test "versions: one newer release is named once, as the newest" {
    run versions_with v0.20.0-alpha.4 "v0.19.0 v0.20.0"
    [ "$status" -eq 0 ]
    [[ "$output" == *"newest         v0.20.0     upgrade with: magpie-admin upgrade"* ]]
    [[ "$output" != *"newer "* ]]
}

@test "versions: several newer releases are listed" {
    run versions_with v0.18.0 "v0.18.0 v0.19.0 v0.20.0"
    [ "$status" -eq 0 ]
    [[ "$output" == *"newest         v0.20.0     upgrade with: magpie-admin upgrade"* ]]
    [[ "$output" == *"newer          v0.19.0 v0.20.0"* ]]
}

@test "versions: on the newest release, no newer line" {
    run versions_with v0.20.0 "v0.19.0 v0.20.0"
    [ "$status" -eq 0 ]
    [[ "$output" == *"this install is on the newest release"* ]]
    [[ "$output" != *"newer "* ]]
}

@test "files.txt lists every lib file magpie-admin loads, and every one in the repo" {
    loaded="$(sed -n 's|^    \. \./\(lib/[A-Za-z0-9_-]*\.sh\)$|\1|p' "$ROOT/selfhost/magpie-admin.sh")"
    [ -n "$loaded" ]
    for f in $loaded; do
        grep -Eq "[[:space:]]$f\$" "$ROOT/selfhost/files.txt" || { echo "loaded, not in files.txt: $f"; return 1; }
    done
    for f in "$ROOT"/selfhost/lib/*.sh; do
        f="selfhost/lib/${f##*/}"
        grep -q "^$f " "$ROOT/selfhost/files.txt" || { echo "in the repo, not in files.txt: $f"; return 1; }
    done
}

@test "every file files.txt lists is in the repo, and it ends with a newline" {
    while read -r from to _rest; do
        case "$from" in '' | '#'*) continue ;; esac
        [ -f "$ROOT/$from" ] || { echo "not in the repo: $from"; return 1; }
    done < "$ROOT/selfhost/files.txt"
    [ "$(tail -c1 "$ROOT/selfhost/files.txt" | od -An -c | tr -d ' ')" = '\n' ]
}
