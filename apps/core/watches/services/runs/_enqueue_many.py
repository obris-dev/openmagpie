"""BatchEnqueueMixin: queue one step's runs over a stream of items at once
(the trigger's window, a backfill's picked items), a chunk at a time.

Split out of `WatchActionRunService` (`_service.py`) so it stays under the
350-line cap; account-scoped like its host (reads `self.account_id`).
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable
from datetime import datetime

from django.db.models import Q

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
        prior_action_id: str,
    ) -> int:
        """Batch-enqueue PENDING runs of one action over a STREAM of feed
        item ids (the trigger window, a backfill's picked items). Returns the count of NEW runs. `kind` is
        the action's kind, denormalized onto each run so its typed result stays
        renderable even if the action is later deleted.

        `prior_action_id` is the step whose runs caused these (a backfill of a
        later step, which picks its items from that step's passes), or "" (the
        trigger, a backfill of the first step); each new run's prior run is
        `_priors`', so it's blank only where an item enters the watch.

        Consumes the iterable in `_ENQUEUE_CHUNK`-sized chunks so memory
        stays O(chunk) regardless of window size (the caller passes an
        id-only keyset iterator), and `batched` re-chunks ANY iterable, so
        even a caller that hands in a fully-materialized list is still
        processed a chunk at a time. Per chunk: one SELECT of the ids that
        already have a run for this action (idempotent re-scan), one
        bulk_create of the rest with `ignore_conflicts` as a race belt
        against a concurrent trigger ; the unique
        (account, watch, feed_item, action) constraint makes a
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
        the count of new rows. One more SELECT finds the new runs' prior
        runs (`_priors`).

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
        new = [fid for fid in feed_item_ids if fid not in have]
        prior = self._priors(watch_id, prior_action_id, new)
        rows = [
            WatchActionRun(
                account_id=self.account_id,
                watch_id=watch_id,
                action_id=action_id,
                kind=kind,
                feed_item_id=fid,
                state=_PENDING,
                scheduled_at=scheduled_at,
                prior_run_id=prior.get(fid, ""),
            )
            for fid in new
        ]
        if not rows:
            return 0
        WatchActionRun.objects.bulk_create(rows, ignore_conflicts=True)
        return len(rows)

    def _priors(self, watch_id: str, prior_action_id: str, feed_item_ids: list[str]) -> dict[str, str]:
        """Each new run's prior run, by item; an item left out gets a blank
        one. One rule for every way a first or re-queued run is written (the
        trigger, any backfill): an item with no entry in the watch (no run
        with a blank prior run) enters it here, so its run is blank. An item
        with an entry points at its run of the source step (`prior_action_id`,
        a later step's backfill: the pass it was picked from) when it has
        one, else at its entry. So a `replace` that deleted an item's entry,
        at the first step or below a step added or moved above it, enters the
        item again the day it runs, and an item never has two entries. An
        item's runs in a watch are one range of the unique key: one query a
        chunk."""
        if not feed_item_ids:
            return {}
        runs = WatchActionRun.objects.filter(
            account_id=self.account_id, watch_id=watch_id, feed_item_id__in=feed_item_ids
        )
        wanted = Q(prior_run_id="") | Q(action_id=prior_action_id) if prior_action_id else Q(prior_run_id="")
        entries: dict[str, str] = {}
        sources: dict[str, str] = {}
        for fid, run_id, prior, action_id in (
            runs.filter(wanted).order_by("id").values_list("feed_item_id", "id", "prior_run_id", "action_id")
        ):
            if not prior:
                entries.setdefault(str(fid), str(run_id))
            if prior_action_id and str(action_id) == prior_action_id:
                sources[str(fid)] = str(run_id)
        return {fid: sources.get(fid) or entry for fid, entry in entries.items()}
