"""BatchEnqueueMixin: queue one step's runs over a stream of items at once
(the trigger's window, a backfill's picked items), a chunk at a time.

Split out of `WatchActionRunService` (`_service.py`) so it stays under the
350-line cap; account-scoped like its host (reads `self.account_id`).
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable
from datetime import datetime

from watches.models import WatchActionRun

from ._common import _ENQUEUE_CHUNK, _PENDING


class BatchEnqueueMixin:
    """Queue PENDING runs of one step over many items, idempotently."""

    account_id: str

    def enqueue_many(
        self,
        *,
        watch_id: str,
        action_id: str,
        kind: str,
        feed_item_ids: Iterable[str],
        scheduled_at: datetime,
        prior_action_id: str = "",
    ) -> int:
        """Batch-enqueue PENDING runs of one action over a STREAM of feed
        item ids (the trigger window). Returns the count of NEW runs. `kind` is
        the action's kind, denormalized onto each run so its typed result stays
        renderable even if the action is later deleted.

        `prior_action_id` is the step whose runs caused these (a backfill of a
        later step, which picks its items from that step's passes): each new
        run's `prior_run_id` is its item's run of that step. Left out (the
        trigger, a backfill of the first step), the runs are where their items
        enter the watch and the prior run stays blank.

        Consumes the iterable in `_ENQUEUE_CHUNK`-sized chunks so memory
        stays O(chunk) regardless of window size (the caller passes an
        id-only keyset iterator), and `batched` re-chunks ANY iterable, so
        even a caller that hands in a fully-materialized list is still
        processed a chunk at a time. Per chunk: one SELECT of the ids that
        already have a run for this action (idempotent re-scan), one
        bulk_create of the rest with `ignore_conflicts` as a race belt
        against a concurrent trigger ; the unique
        (account, watch, action, feed_item) constraint makes a
        double-insert a silent no-op. The 'new' count comes from the
        pre-filter; under a real race it may over-count by the few rows the
        DB silently dropped, which is fine for a progress total."""
        created = 0
        # strict=False: the final chunk is intentionally short (a window is
        # rarely an exact multiple of the chunk size). strict=True would
        # raise on the remainder.
        for chunk in itertools.batched(feed_item_ids, _ENQUEUE_CHUNK, strict=False):
            created += self._enqueue_chunk(
                watch_id=watch_id,
                action_id=action_id,
                kind=kind,
                feed_item_ids=chunk,
                scheduled_at=scheduled_at,
                prior_action_id=prior_action_id,
            )
        return created

    def _enqueue_chunk(
        self,
        *,
        watch_id: str,
        action_id: str,
        kind: str,
        feed_item_ids: tuple[str, ...],
        scheduled_at: datetime,
        prior_action_id: str,
    ) -> int:
        """One chunk: SELECT existing ids, bulk_create the rest. Returns
        the count of new rows. With `prior_action_id`, one more SELECT finds
        each item's run of that step, its new run's prior run.

        Precondition: len(feed_item_ids) <= _ENQUEUE_CHUNK ; the chunk
        feeds an `IN (...)` whose bind-param count must stay under the
        backend ceiling (SQLite caps at 999). `enqueue_many` guarantees
        this via batched() ; the guard catches a direct/out-of-band caller
        before the DB throws a cryptic 'too many SQL variables'. Because
        the chunk is bounded, one bulk_create is one INSERT ; no
        `batch_size` split needed."""
        if len(feed_item_ids) > _ENQUEUE_CHUNK:
            raise ValueError(f"chunk of {len(feed_item_ids)} exceeds _ENQUEUE_CHUNK={_ENQUEUE_CHUNK}")
        have = set(
            WatchActionRun.objects.filter(
                account_id=self.account_id,
                watch_id=watch_id,
                action_id=action_id,
                feed_item_id__in=feed_item_ids,
            ).values_list("feed_item_id", flat=True)
        )
        prior = self._runs_of(watch_id, prior_action_id, feed_item_ids) if prior_action_id else {}
        rows = [
            WatchActionRun(
                account_id=self.account_id,
                watch_id=watch_id,
                action_id=action_id,
                kind=kind,
                feed_item_id=fid,
                state=_PENDING,
                scheduled_at=scheduled_at,
                prior_run_id=prior[fid] if prior_action_id else "",
            )
            for fid in feed_item_ids
            if fid not in have
        ]
        if not rows:
            return 0
        WatchActionRun.objects.bulk_create(rows, ignore_conflicts=True)
        return len(rows)

    def _runs_of(self, watch_id: str, action_id: str, feed_item_ids: tuple[str, ...]) -> dict[str, str]:
        """Each item's run of one step in the watch, by item (at most one: a
        step runs on an item once). Raises for an item with none: a later
        step's backfill picks only items that step passed, so every one has
        a run there."""
        runs = dict(
            WatchActionRun.objects.filter(
                account_id=self.account_id, watch_id=watch_id, action_id=action_id, feed_item_id__in=feed_item_ids
            ).values_list("feed_item_id", "id")
        )
        missing = [fid for fid in feed_item_ids if fid not in runs]
        if missing:
            raise ValueError(f"no run of step {action_id} for items {missing[:5]}")
        return {fid: str(run_id) for fid, run_id in runs.items()}
