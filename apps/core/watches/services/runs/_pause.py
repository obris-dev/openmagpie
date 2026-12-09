"""RunPauseMixin: a paused watch holds its queue. Mixed into
`WatchActionRunService`, which provides `self.account_id`.

Pausing a watch moves its queued runs (pending, and a failure still under its
retry cap) to PAUSED, which neither the drain nor the digest flush picks up;
resuming moves them back to PENDING. A RUNNING run is left alone and
finishes. Both run inside the transaction that turns the watch off or on
(`WatchCursorsMixin._save_active`), whose UPDATE of the watch row also
serializes them against anything queuing a run for the watch.

Every way of queuing a run (`enqueue`, `enqueue_many`, `enqueue_advance_batch`)
asks `queue_state_for` what it starts as, from the watch id it's given, so no
caller can queue a runnable run for a paused watch.
"""

from __future__ import annotations

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from openmagpie_schema.watch_enums import WatchActionRunState
from watches.models import WatchActionRun

from ._common import _FAILED, _PAUSED, _PENDING

# What a pause holds: a run waiting to be claimed, or a failure the drain
# would retry (no completed_at: it hasn't used up its attempts).
_HELD = Q(state=_PENDING) | Q(state=_FAILED, completed_at__isnull=True)


def queue_state_for(account_id: str, watch_id: str, /) -> WatchActionRunState:
    """What a run queued for the watch starts as (`WatchService.queue_state`:
    PENDING while it's on, PAUSED while it's off), read under the watch row's
    lock so a pause or resume serializes with the queuing. That lock lasts
    until the caller's transaction commits, so it must be inside one: raises
    RuntimeError otherwise, instead of a run queued unlocked."""
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("queuing a run must happen inside a transaction (it locks the watch row)")
    # Imported here: the watch service imports the run service.
    from watches.services.watches import WatchService

    return WatchService(account_id=account_id).queue_state(watch_id)


class RunPauseMixin:
    account_id: str

    def hold_queue(self, watch_id: str, /) -> int:
        """Move a watch's queued runs to PAUSED; returns how many. Attempts,
        error and `scheduled_at` are kept, so the retry cap and the order hold
        after a resume. One UPDATE over the watch's runs (the unique key's
        `(account_id, watch_id)` prefix)."""
        return (
            WatchActionRun.objects.filter(account_id=self.account_id, watch_id=watch_id)
            .filter(_HELD)
            .update(state=_PAUSED, updated_at=timezone.now())
        )

    def release_queue(self, watch_id: str, /) -> int:
        """Move a watch's PAUSED runs back to PENDING; returns how many. A
        digest step's runs go back to its window, which stayed open while they
        were held (`WatchDigestWindowService.close_if_drained`)."""
        return WatchActionRun.objects.filter(account_id=self.account_id, watch_id=watch_id, state=_PAUSED).update(
            state=_PENDING, updated_at=timezone.now()
        )
