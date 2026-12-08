"""RunCountsMixin: how many runs each of several steps (actions) has, by
state, split into finished and unfinished. Backs a watch's summary (every
step of its chain in one answer).

Split out of `WatchActionRunService` (`_service.py`) so it stays under the
350-line cap; account-scoped like its host (reads `self.account_id`).

A run's `completed_at` is set exactly when it can't change any more (a
terminal state, or a failure that hit the retry cap; see `completion_ts`),
so it splits the two halves: finished = completed in the range, unfinished =
no `completed_at` (pending, running, a failure still retrying). Both queries
filter `action_id IN` the steps, which `watchrun_activity_state_idx
(account_id, action_id, completed_at, state)` serves with the range or the
IS NULL, `state` included for the GROUP BY.
"""

from __future__ import annotations

import builtins
import logging
from collections.abc import Iterable
from datetime import datetime
from typing import NamedTuple

from django.db.models import Count, QuerySet

from openmagpie_schema.watch_enums import WatchActionRunState
from watches.models import WatchActionRun

logger = logging.getLogger("watches")


class StepRunCounts(NamedTuple):
    """One step's run counts by state: `finished` within the range,
    `unfinished` the live queue now (not bound by the range)."""

    finished: dict[WatchActionRunState, int]
    unfinished: dict[WatchActionRunState, int]


class RunCountsMixin:
    """A watch's per-step run counts. Mixed into `WatchActionRunService`,
    which provides `self.account_id`.

    What bounds each query: the finished one reads every run the steps
    completed in the range (a week of their throughput times the chain's
    length, at most); the unfinished one reads the current queue (its depth
    grows when a backfill is queued or a delivery's target is down). Neither
    pages, so a very busy watch over a long range is the case to watch."""

    account_id: str

    def counts_for_actions(
        self, action_ids: Iterable[str], /, *, since: datetime, until: datetime | None = None
    ) -> builtins.dict[str, StepRunCounts]:
        """Each step's counts, as {action id: StepRunCounts}: two grouped
        queries whatever the number of steps. Every given id has an entry
        (empty maps when it has no runs)."""
        ids = builtins.list(action_ids)
        counts = {action_id: StepRunCounts(finished={}, unfinished={}) for action_id in ids}
        if not ids:
            return counts
        steps = WatchActionRun.objects.filter(account_id=self.account_id, action_id__in=ids)
        finished = steps.filter(completed_at__gte=since)
        if until is not None:
            finished = finished.filter(completed_at__lt=until)
        for action_id, state, n in _by_step_and_state(finished):
            counts[action_id].finished[state] = n
        for action_id, state, n in _by_step_and_state(steps.filter(completed_at__isnull=True)):
            counts[action_id].unfinished[state] = n
        return counts


def _by_step_and_state(runs: QuerySet[WatchActionRun]) -> builtins.list[tuple[str, WatchActionRunState, int]]:
    """(action id, state, how many) for each pair present: one GROUP BY. A
    stored state the enum doesn't know (a degenerate or legacy row) is logged
    as an error and left out, the run list's per-row fail-safe: one bad row
    must not 500 a page that shows the counts."""
    rows = runs.values("action_id", "state").annotate(n=Count("id")).values_list("action_id", "state", "n")
    known: builtins.list[tuple[str, WatchActionRunState, int]] = []
    for action_id, state, n in rows:
        try:
            known.append((action_id, WatchActionRunState(state), n))
        except ValueError:
            logger.error("%d run(s) of action %s have an unknown state %r; left out of its counts", n, action_id, state)
    return known
