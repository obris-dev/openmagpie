"""Operator-facing `WatchActionRun.error` messages.

A run's `error` is surfaced in the runs audit (CLI / API), so it is
EXTERNAL-facing text: a plain-language explanation of what happened, never
a raw exception. No `type(exc).__name__`, no library internals, no payload
contents ; those leak implementation detail and can carry sensitive data.
The raw cause is written to the server logs (keyed by run id) at the point
of failure, so an operator who needs the exact error can still find it ;
this module is just the human-readable surface.

One home for every such string so the no-leak policy is reviewable in a
single place instead of drifting across the drain, the reaper, and each
action impl.
"""

# Permanent defects (run state ERRORED) ; retrying cannot help.
ACTION_GONE = "This action was removed before the item could be processed."
ITEM_GONE = "The source item is no longer available (it may have aged out of retention)."
NO_EXECUTOR = "This action type can't be run by the current server."
ITEM_UNREADABLE = "The source item couldn't be read (its stored format is no longer recognized)."
CONFIG_INVALID = "This action's configuration is invalid and can't be run."
RESULT_INVALID = "The action produced a result that doesn't match its registered result schema."

WEBHOOK_BLOCKED = "The webhook destination is not allowed by server policy."
WEBHOOK_REJECTED = "The webhook endpoint rejected the request (check the URL and credentials)."
WEBHOOK_SAVED_GONE = "The saved webhook this step sends to is gone; pick another in the step."
WEBHOOK_SAVED_INVALID = (
    "The saved webhook this step sends to doesn't pass today's checks; edit it in Settings | Webhooks."
)
WEBHOOK_SAVED_UNREADABLE = (
    "The saved webhook this step sends to can't be read anymore (this server's encryption key changed); "
    "enter its URL and sign-in again in Settings | Webhooks."
)
WEBHOOK_REDIRECT = "The webhook endpoint returned a redirect; point the URL at its final destination."
WEBHOOK_SAVED_REDIRECT = (
    "The saved webhook's endpoint returned a redirect; point its URL at its final destination in Settings | Webhooks."
)
WEBHOOK_SAVED_REJECTED = (
    "The saved webhook's endpoint rejected the request (check its URL and sign-in in Settings | Webhooks)."
)
BOWER_BLOCKED = "The OpenBower destination is not allowed by server policy."
BOWER_REDIRECT = "OpenBower answered with a redirect; give the action the signal's webhook URL as OpenBower shows it."
BOWER_URL_GONE = (
    "OpenBower no longer takes this step's webhook URL (rotated, or the signal deleted); "
    "give the step the signal's current one."
)
BOWER_SAVED_GONE = "The saved OpenBower signal this step sends to is gone; pick another in the step."
BOWER_SAVED_UNREADABLE = (
    "The saved OpenBower signal this step sends to can't be read anymore (this server's encryption key "
    "changed); enter its webhook URL again in Settings | OpenBower."
)
BOWER_SAVED_INVALID = (
    "The saved OpenBower signal this step sends to has a webhook URL that doesn't pass today's checks; "
    "enter its current one in Settings | OpenBower."
)
BOWER_SAVED_REDIRECT = (
    "OpenBower answered with a redirect; enter the signal's webhook URL as OpenBower shows it in Settings | OpenBower."
)
BOWER_SAVED_URL_GONE = (
    "OpenBower no longer takes the saved signal's webhook URL (rotated, or the signal deleted); "
    "enter its current one in Settings | OpenBower."
)
# Its reason is the run's result's `error` code and `detail`, OpenBower's words, when it kept them.
BOWER_REJECTED = "OpenBower refused the rows."
# A Slack step's post. Its reason is the run's result's `error`, Slack's code, when it gave one.
SLACK_CONNECTION_GONE = "The Slack connection this step posts through is gone: pick another in the step."
SLACK_CONNECTION_UNUSABLE = (
    "The Slack connection this step posts through can't be used as saved (its bot token or its settings): "
    "enter its bot token again."
)
SLACK_ADDRESS_BLOCKED = (
    "The API address of the Slack connection this step posts through is one this server doesn't call: "
    "point the connection at an address it may call."
)
SLACK_BLOCKED = "The Slack connection's API address is not allowed by server policy."
SLACK_REDIRECT = "The Slack connection's API address answered with a redirect: check it on the connection."
SLACK_NOT_SLACK = "The Slack connection's API address didn't answer as Slack's API: check it on the connection."
SLACK_NOT_IN_CHANNEL = "The Slack app isn't in this step's channel: invite it to the channel."
SLACK_RECIPIENT_GONE = (
    "Slack can't find this step's channel or person (deleted, archived or deactivated): pick another in the step."
)
SLACK_TOKEN_REFUSED = (
    "Slack no longer takes the bot token of the connection this step posts through: enter its current one."
)
SLACK_SCOPE_MISSING = (
    "The Slack app is missing a permission it needs to post: reinstall it from OpenMagpie's manifest, "
    "then enter its bot token again."
)
SLACK_REFUSED = "Slack refused the post."
SLACK_RATE_LIMITED = "Slack asked to slow down."

# Transient failures (run state FAILED) ; retried until attempts run out.
# Only the cause: what happens next (a retry at its backoff, or nothing until
# a paused watch resumes) is said by whoever shows it, from the run's state
# and its watch, so the stored text can't contradict it.
TRANSIENT = "A temporary problem occurred while running this action."
TIMED_OUT = "The run exceeded its time limit."
# Terminal: timed out AND ran out of retries (claim won't re-take it). NOT
# "will retry" ; that lie is exactly what this distinct message exists to avoid.
TIMED_OUT_EXHAUSTED = "The run repeatedly timed out and has exhausted its retry attempts."
# Terminal: a digest item kept failing to deliver and ran out of retries (the
# flush won't re-gather it). Mirrors TIMED_OUT_EXHAUSTED for the batch path.
TRANSIENT_EXHAUSTED = "This item repeatedly failed to deliver and has exhausted its retry attempts."

# Backfill-job `error` text (WatchActionBackfill.error), surfaced by
# `magpie backfill status`. Same no-leak policy; kept here so the
# backfill reaper + processor don't drift their own inline strings.
BACKFILL_TARGET_GONE = "The target action was removed before the backfill could run."
BACKFILL_WATCH_GONE = "The watch was removed before the backfill could run."
BACKFILL_TIMED_OUT = "The backfill exceeded its time limit and was reset to retry."
BACKFILL_TIMED_OUT_EXHAUSTED = "The backfill repeatedly timed out and has exhausted its retry attempts."


# An LLM step's connection (`integrations.services.ConnectionNeeded`, by its problem).
NO_LLM_CONNECTION = "This account has no LLM connection to run it on."
LLM_CONNECTION_GONE = "The LLM connection this step runs on is gone: pick another for it, or run it on the default."
LLM_CONNECTION_UNUSABLE = (
    "The LLM connection this step runs on can't be used as saved (its key, its settings or its address): "
    "check it and enter it again."
)
LLM_ADDRESS_BLOCKED = (
    "The address of the LLM connection this step runs on is a private one, which this server doesn't call: "
    "point the connection at an address it may call."
)


def engine_rejected(*, reasoning_effort_sent: str) -> str:
    """The LLM answered, but rejected the request as malformed/unauthorized/not-found
    (a 4xx retrying can't fix): its connection's settings, not a transient blip.
    Names the reasoning setting only when the refused request carried it."""
    named = "address, API key, model, and reasoning"
    if not reasoning_effort_sent:
        named = "address, API key, and model"
    return f"The LLM rejected the request as misconfigured (check its connection's {named})."
