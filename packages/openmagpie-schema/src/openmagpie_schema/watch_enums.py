"""Watch-domain discriminator enums (shared, zero-Django).

The Python-side source of truth for the watch `kind` / run `state` /
delivery cadence values. They live HERE (not server-only) so both the
server AND the magpie CLI type against the same enum instead of branching
on magic strings ("no state magic strings" convention). The server's
`watches.constants` re-exports these so `watches.constants.X` keeps
working ; the DB columns stay bare CharFields (no `choices=`), so adding /
removing a value never forces a migration.
"""

from enum import StrEnum


def choices(enum: type[StrEnum]) -> str:
    """Pipe-joined enum values for help text / error messages, derived from
    the enum so a hand-listed copy can't drift ("no state magic strings")."""
    return " | ".join(e.value for e in enum)


class WatchActionKind(StrEnum):
    """The kind of node in a watch's action chain ; selects the impl + the
    config/result contract. Each kind's config, result, wire members and role
    are its entry in `watch.ACTION_KINDS`. Delivery cadence (instant vs
    digest), on every delivery kind, is a `delivery` field in the action's
    config, NOT a separate kind.
    """

    SEMANTIC_FILTER = "semantic_filter"
    EXTRACT = "extract"
    WEBHOOK = "webhook"
    BOWER = "bower"
    SLACK = "slack"
    LOG = "log"


# The built-in action kinds as a plain-string set. Exported so the action
# unions (`watch/_nodes.py`, `_node_inputs.py`, `_runs.py`) and the CLI's error
# filter derive the plugin-fallback reject-set from ONE place instead of
# re-deriving `frozenset(k.value ...)` each.
BUILTIN_ACTION_KINDS = frozenset(k.value for k in WatchActionKind)


class ActionRole(StrEnum):
    """What a kind does in its chain, one per kind: FILTER decides whether an
    item goes on (a pass GATES the chain), EXTRACT hydrates fields onto the
    run, DELIVERY sends the item to a receiver or writes it to the server
    log. Activity reads FILTER and DELIVERY: its Delivered list and figures,
    and its setup's filter and delivery steps (an empty list's "Add a ...").
    Its Filtered out and Failed lists take every kind, with a role or not."""

    FILTER = "filter"
    EXTRACT = "extract"
    DELIVERY = "delivery"


class BowerColumnType(StrEnum):
    """OpenBower column types a bower connect derives and matches against
    (OpenBower's own vocabulary). A signal can hold others; a column of a
    type not listed here takes no item field."""

    TEXT = "text"
    NUMBER = "number"
    URL = "url"
    DATETIME = "datetime"
    DATE = "date"


class DeliveryCadence(StrEnum):
    """Cadence of a DELIVERY action (`ActionRole.DELIVERY`): emit per item, or
    batch a window into one emission. A field in the action's config, not
    a separate kind."""

    INSTANT = "instant"
    DIGEST = "digest"


class WebhookMethod(StrEnum):
    """HTTP verb a webhook action delivers with. Body-bearing verbs only:
    GET (no body) is deferred (it would map item fields to query params, a
    separate shape). PUT / PATCH are idempotent, which pairs with the
    delivery dedup."""

    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"


class WebhookAuthKind(StrEnum):
    """How a webhook authenticates to its receiver (`WebhookConfig.auth`):
    a Bearer token, Basic username + password (the server encodes them), or
    a key in a header the receiver names."""

    BEARER = "bearer"
    BASIC = "basic"
    API_KEY = "api_key"


class WatchActionDeliveryState(StrEnum):
    """Lifecycle of one WatchActionDelivery (one outbound HTTP call attempt).

    PENDING is set when the row is created, just before the call; the
    response moves it terminal. Mirrors the delivery half of
    `WatchActionRunState`:
      - SUCCEEDED : a 2xx response.
      - ERRORED   : a PERMANENT failure (blocked destination, redirect, a
                    non-retryable 4xx) ; the call won't be retried.
      - FAILED    : a TRANSIENT failure (5xx / 408 / 429 / connect / timeout).
                    The owning run stays retryable, so a later attempt makes a
                    NEW delivery row.
    """

    PENDING = "pending"
    SUCCEEDED = "succeeded"
    ERRORED = "errored"
    FAILED = "failed"


class WatchActivityWindow(StrEnum):
    """Bounded time windows for the action-activity and Activity summaries,
    selected by a client and resolved to concrete `(since, until)` bounds
    SERVER-side (one source of truth, server clock). Applied by run
    EVALUATION time (`completed_at`); Activity's entered by when its runs
    were created. No unbounded 'all' value: a count is always over a finite
    range. Default is `WEEK`.
    """

    DAY = "24h"
    YESTERDAY = "yesterday"
    WEEK = "7d"
    MONTH = "30d"


class ActivityList(StrEnum):
    """Which runs an Activity list holds, across an account's watches: the
    stage its posts reached (`/v1/activity?stage=`). Each is a fact about one run, read from the
    run alone, never from the watch's chain as it is now:
      - ENTERED: the item came into the watch (its entry, the run with no
        prior run: every other run names an earlier run of the item there,
        the one that caused it or its entry). An item enters a watch once,
        again only when a `replace` backfill deletes its entry; listed and counted by when the run was created, the other
        finished lists by when they finished.
      - FILTERED_OUT: a filter held it back (a gated run).
      - DELIVERED: a delivery step succeeded on it (a webhook, OpenBower or
        Slack run sent it, or a log step wrote it), wherever that step sits in the
        chain. An item sent to two receivers is two deliveries.
      - FAILED: a step gave up on it (failed on its last try, or errored).
      - WAITING: still on its way (a run with no completion: queued,
        running, retrying, or held while its watch is paused).
    """

    ENTERED = "entered"
    FILTERED_OUT = "filtered_out"
    DELIVERED = "delivered"
    FAILED = "failed"
    WAITING = "waiting"


class ActivitySeriesBucket(StrEnum):
    """How long one point of Activity's counts over time covers: an hour for a
    range of two days or less, else a day, each in the reader's time zone."""

    HOUR = "hour"
    DAY = "day"


class ActivityRowStatus(StrEnum):
    """What one Activity row's run was, from the run alone: PASSED (a step that
    doesn't deliver ran on the item: a filter let it through, an extract step
    handled it), FILTERED_OUT, DELIVERED, FAILED or WAITING, as
    in `ActivityList`, or SKIPPED (a step that chose not to run on it). An
    entered list's rows are what the item's first step did, any of these;
    every other list's rows carry its own name. Where an item went next is
    its journey (its run's detail)."""

    PASSED = "passed"
    FILTERED_OUT = "filtered_out"
    DELIVERED = "delivered"
    FAILED = "failed"
    WAITING = "waiting"
    SKIPPED = "skipped"


class WatchActionRunState(StrEnum):
    """Lifecycle of one WatchActionRun (one action executing one item).

    The runner advances the chain to the next action IFF a run reaches
    `SUCCEEDED`. The control-flow fact lives in this column so the audit
    log is self-documenting (the score etc. stay in `result`).

    Terminal states, and how the drain treats each:
      - SUCCEEDED : ran, score met threshold -> advance the chain.
      - GATED     : ran cleanly, score below threshold -> chain stops. Not
                    a failure ; the expected "didn't pass the filter" path.
      - FAILED    : a TRANSIENT error (engine down, timeout, bad response).
                    Retryable -> the drain re-claims it until attempts hit
                    WATCH_RUN_MAX_ATTEMPTS, then it stays FAILED.
      - ERRORED   : a PERMANENT backend defect (e.g. a feed item whose
                    stored data can't be rehydrated). Terminal, NEVER
                    retried ; distinct from FAILED so an audit query can
                    tell "broken, look at it" from "transient, gave up".
      - SKIPPED   : a DELIBERATE non-run (a policy chose not to run this
                    action). Reserved for that intent ; NOT used for defects
                    (use ERRORED). Pausing a watch writes nothing to its runs:
                    they stay as they are and simply aren't picked up.
    Non-terminal: PENDING (queued) -> RUNNING (claimed by the drain).
    """

    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    GATED = "gated"
    FAILED = "failed"
    ERRORED = "errored"
    SKIPPED = "skipped"


# State classification — the SINGLE source of truth, referenced instead of
# re-listing states across the drain, the services, and the CLI summary.
#
#   BACKLOG    : not run to a resting state yet (the live queue).
#   CLAIMABLE  : the drain may pick it up — PENDING (never run) or FAILED
#                (transient, retryable while under the attempts cap).
#   TERMINAL   : reached a final resting state ; never re-claimed. NOTE FAILED
#                is NOT here: it's terminal ONLY once attempts are exhausted,
#                which needs the attempts count, so terminality of a FAILED
#                run is decided alongside the cap (see the server's
#                `completion_ts`), not by membership in this set.
#   FAILED     : ran and gave no result: FAILED (transient, retryable while
#                under the cap) or ERRORED (permanent).
#
# A retryable FAILED (transient, under the cap) is therefore in NEITHER
# BACKLOG_STATES nor TERMINAL_STATES — it's classified positionally by
# completion_ts (no completed_at => "retrying"). So BACKLOG_STATES is the
# pending+running queue only and deliberately UNDERCOUNTS the live work ; a
# caller wanting the full live queue adds the retry-pending failures
# (FAILED with no completed_at) — what the summary's `retrying` bucket is.
BACKLOG_STATES = frozenset({WatchActionRunState.PENDING, WatchActionRunState.RUNNING})
CLAIMABLE_STATES = frozenset({WatchActionRunState.PENDING, WatchActionRunState.FAILED})
TERMINAL_STATES = frozenset(
    {
        WatchActionRunState.SUCCEEDED,
        WatchActionRunState.GATED,
        WatchActionRunState.ERRORED,
        WatchActionRunState.SKIPPED,
    }
)

FAILED_STATES = frozenset({WatchActionRunState.FAILED, WatchActionRunState.ERRORED})


class WatchActionBackfillState(StrEnum):
    """Lifecycle of one WatchActionBackfill job (a queued request to re-run an
    action over the previous step's passes).

    The `process_due_backfills` cron claims a PENDING job (CAS -> RUNNING), does
    the select/delete/enqueue, then marks it terminal:
      - DONE   : the setup finished, and the enqueued runs are now the drain's job.
      - FAILED : same dual meaning as a run's FAILED, transient-until-exhausted, and
                 (like a run) readable off `completed_at`: FAILED with `completed_at`
                 UNSET is retryable (the reaper cleared it so claim_due re-picks it);
                 FAILED with `completed_at` SET is terminal (attempts hit the cap). The
                 reaper resets a stale RUNNING to FAILED (retryable, `completed_at`
                 cleared), and a permanent setup defect (source action gone) fails with
                 attempts bumped to the cap AND `completed_at` stamped, so it isn't
                 re-claimed. Terminality is the attempts cap / `completed_at`, not the
                 state alone.
    A RUNNING job whose worker died is reaped to FAILED (retryable), so a crash
    mid-setup is retried, safe because the setup is idempotent and guarded by the
    job's `replace_deleted_at` delete-once marker.
    """

    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


# The cron claims PENDING (or a retryable FAILED under the attempts cap) and reaps
# stale RUNNING. Terminality of a FAILED job (like a run's) is decided by the
# attempts cap, not set membership, so there's no BACKFILL_TERMINAL_STATES set.
BACKFILL_CLAIMABLE_STATES = frozenset({WatchActionBackfillState.PENDING, WatchActionBackfillState.FAILED})


class ActionResourceKind(StrEnum):
    """What a step can point at that's saved apart from it, set up once and
    shared (`WatchActionConfigBase.resource`): a delivery step's destination,
    what its Send to picks (a saved webhook, a saved OpenBower signal, a
    Slack connection), or the LLM connection a filter or Extract step runs on. Recorded beside the step
    so the steps using one are one lookup (its Used by, its delete refused
    while any do); a step on the default LLM records none, and the
    default's Used by counts it."""

    WEBHOOK = "webhook"
    OPENBOWER_SIGNAL = "openbower_signal"
    LLM_CONNECTION = "llm_connection"
    SLACK_CONNECTION = "slack_connection"
