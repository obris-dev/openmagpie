"""WatchActionRunService: enqueue + claim + complete watch-action runs.

The stateful queue under the trigger/drain crons:
  - the TRIGGER (`process_due_watches`) calls `enqueue_many` to create
    the first PENDING run for new feed items (a backfill queues through
    it too); each run's prior run comes from `_priors`, blank only where
    an item enters its watch.
  - the DRAIN (`process_due_runs`) calls `Global.reap_stale`, then
    `Global.claim_due` (a CAS that flips PENDING/FAILED -> RUNNING and
    burns an attempt), runs the action, and calls `complete` (terminal
    state + result) ; on SUCCEEDED it queues the next chain action
    (`enqueue_advance_batch`, the finished run as its prior run).

Both `claim_due` and `complete` are compare-and-swap UPDATEs keyed on
(state, attempts), so the row IS the lock at BOTH ends: overlapping drains
can't double-claim, and a drain whose claim was reaped + re-taken mid-judge
can't double-complete (its stale `complete` matches no row and returns
None, so it never advances the chain). A run that crashes mid-flight is
left RUNNING and recovered by `reap_stale`. Retries are bounded by
`attempts < WATCH_RUN_MAX_ATTEMPTS`.

Split across the subpackage: `_common` (state constants), `_drain`
(`WatchActionRunGlobal` + the `_due` filter, the cross-tenant cron
surface), `_service` (`WatchActionRunService`, the account-scoped surface)
and its mixins: `_enqueue_many` (queueing a stream of items),
`_backfill_select`, `_counts`, `_listing`, `_activity` (Activity across an
account's watches) and `_series` (its figures over time); `_windows` (the run windows a backfill or export reads).
"""

from ._activity import page_time, run_outcome
from ._drain import WatchActionRunGlobal
from ._series import series_zone
from ._service import WatchActionRunService

__all__ = ["WatchActionRunGlobal", "WatchActionRunService", "page_time", "run_outcome", "series_zone"]
