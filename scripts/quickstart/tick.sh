#!/bin/sh
#
# Score the seeded backlog: run one pipeline pass (poll -> trigger -> drain ->
# digest), but ONLY if the LLM answers and accepts its settings - else every
# semantic_filter call fails. That's `manage.py engine_status` for the
# quickstart's account (its LLM connection checked now, in-container, so it
# reaches the LLM the same way a judge will); on failure we skip the tick and
# print what to check on the account's LLM connection and re-run. Run by
# the quickstart (scripts/quickstart/run.sh) after seeding, and runnable on its
# own (like `make local-tick`, but without its email send, deleted-feed
# cleanup and LLM connection check pass, which a local trial doesn't need).
#
# POSIX sh (part of the portable quickstart trio).
set -eu

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

# Shared helpers (manage()). Sourced after cd so the path resolves.
# shellcheck source=/dev/null
. ./scripts/quickstart/_lib.sh

# The one reachability check (the connection's check). A standalone run lets its
# stderr (what's wrong with the LLM connection) through; the quickstart keeps its
# output clean and relies on the recovery message below. Either way, a failure
# skips the tick: the example stays seeded, just unscored until an LLM is set.
if [ -n "${OPENMAGPIE_QUICKSTART:-}" ]; then
    manage engine_status --email "$(seed_email)" >/dev/null 2>&1 && _reachable=1 || _reachable=0
else
    manage engine_status --email "$(seed_email)" >/dev/null && _reachable=1 || _reachable=0
fi
if [ "$_reachable" = 0 ]; then
    echo "The account's LLM connection didn't answer, or refused its settings (its key, its address, or its default model), so the example wasn't scored (everything else is seeded and ready). To score it: make sure that LLM is running and reachable from the containers (one on this machine is localhost; on Linux it has to listen beyond 127.0.0.1, e.g. Ollama with OLLAMA_HOST=0.0.0.0), and that the connection's key and default model are right, or edit the account's LLM connection to point at another. Then run make local-tick. Editing ENGINE_BASE_URL in apps/core/.env no longer changes an account that exists."
    exit 0
fi

echo "LLM reachable. Scoring your backlog now: the semantic filter calls your LLM once per post, so this can take a minute. Progress, an ETA, and any matches stream below as they happen."
# poll -> trigger -> backfill -> drain -> digest (the scoring stages of `make
# local-tick`, without its send_outbound_emails). process_due_backfills runs
# BEFORE the drain so a queued backfill's freshly-enqueued runs drain the same
# tick. The seeded watch delivers via `log` (instant), so the digest flush is a
# no-op for it, but running it means a watch that adds a webhook + digest delivery
# still gets flushed. send_outbound_emails is skipped on purpose: email is a
# hosted-only concern, not part of a local trial.
if manage poll_due_feeds && manage process_due_watches && manage process_due_backfills && manage process_due_runs && manage process_due_digests; then
    tick_msg="Tick done. Posts that cleared the threshold printed above, tagged with the watch's prefix (e.g. [quickstart]); a backlog can also score zero on the first pass."
    # The quickstart (run.sh) prints its own consolidated next-steps with the
    # activity command + login, so it sets OPENMAGPIE_QUICKSTART to suppress this
    # hint and avoid saying it twice; a standalone tick still shows it.
    if [ -z "${OPENMAGPIE_QUICKSTART:-}" ]; then
        # No pipefail under POSIX sh, so a print-activity hiccup just yields an
        # empty aid (tail still succeeds) and we fall back to the generic hint;
        # the `|| aid=""` is a harmless guard for any other capture failure.
        aid="$(manage seed_quickstart --print-activity 2>/dev/null | tr -d '\r' | tail -1)" || aid=""
        if [ -n "$aid" ]; then
            tick_msg="$tick_msg See the filter: magpie watch action get $aid ; what it matched: magpie activity list --action $aid (after magpie auth login)."
        else
            tick_msg="$tick_msg Re-check anytime: magpie activity list --action <action_id> (ids are in the seed summary above)."
        fi
    fi
    echo "$tick_msg"
else
    echo "A pipeline stage exited with an error (see the output above). Fix what it reports, then re-run: make local-tick"
fi

# Heartbeat after the tick, mirroring `make local-tick` (this script is local-tick
# minus the hosted-only email send, the deleted-feed cleanup and the connection check pass). Self-throttled + best-effort: it no-ops unless
# telemetry is on (not opted out) AND ~a day has elapsed, so it's safe to run every tick; the
# `|| true` keeps a telemetry hiccup from failing the tick under `set -e`, and the
# emit is silent so it doesn't clutter the quickstart output.
manage emit_telemetry_heartbeat >/dev/null 2>&1 || true
