"""enqueue_next: advance SUCCEEDED run(s) to the next chain action.

Shared by the drain (per-item) and the digest flush (per-batch) so the
instant-vs-digest decision lives in one place. Call INSIDE a transaction:
a digest next opens its window via select_for_update.
"""

from __future__ import annotations

import builtins
from datetime import datetime

from watches.models import WatchAction, WatchActionRun
from watches.services import WatchActionRunService, WatchActionService, WatchService

from .schedule import run_due_at


def enqueue_next(run: WatchActionRun, action: WatchAction, *, now: datetime) -> None:
    """Enqueue the run for `action`'s successor in the chain (no-op if
    `action` is the tail). An instant successor is scheduled now ; a digest
    successor joins its digest window (scheduled at the window close)."""
    enqueue_next_batch([run], action, now=now)


def enqueue_next_batch(runs: builtins.list[WatchActionRun], action: WatchAction, *, now: datetime) -> None:
    """Batch variant: advance every run in `runs` (all of the same `action`,
    e.g. a flushed digest batch) to the shared successor. The successor is
    identical for the whole batch, so next_in_chain is resolved ONCE, a digest
    window is opened ONCE, and the successor runs are enqueued in ONE
    bulk insert (enqueue_advance_batch) — no per-run re-query or round trip
    (the N+1 the per-item loop would otherwise incur). No-op on an empty batch
    or a tail action."""
    if not runs:
        return
    account_id = str(runs[0].account_id)
    watch_id = str(runs[0].watch_id)
    if any(str(run.watch_id) != watch_id for run in runs):
        raise ValueError(f"a batch advance spans watches (action {action.id}); its runs share one action's watch")
    nxt = WatchActionService(account_id=account_id).next_in_chain(action)
    if nxt is None:
        return
    scheduled_at = run_due_at(nxt, now=now)
    WatchActionRunService(account_id=account_id).enqueue_advance_batch(
        action_id=str(nxt.id),
        kind=str(nxt.kind),
        scheduled_at=scheduled_at,
        # Held when the watch was paused while the run ran (locks the watch
        # row, so a pause committing meanwhile is serialized with this).
        state=WatchService(account_id=account_id).queue_state(watch_id),
        rows=[(str(run.watch_id), str(run.feed_item_id), str(run.id)) for run in runs],
    )
