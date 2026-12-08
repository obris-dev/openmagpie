"""RunListingMixin: an action's run list, the audit log the activity
endpoint, the CLI and the web's step page read. Mixed into
`WatchActionRunService`, which provides `self.account_id`; the time windows
are `apply_run_windows` (`_windows.py`), shared with the backfill."""

from __future__ import annotations

import builtins
from collections.abc import Collection
from datetime import datetime

from watches.models import WatchActionRun

from ._windows import apply_run_windows


class RunListingMixin:
    account_id: str

    def list_for_action(
        self,
        action_id: str,
        /,
        *,
        watch_id: str | None = None,
        after: str | None = None,
        limit: int = 50,
        states: Collection[str] = (),
        finished: bool | None = None,
        completed_since: datetime | None = None,
        completed_until: datetime | None = None,
        occurred_since: datetime | None = None,
        occurred_until: datetime | None = None,
    ) -> builtins.list[WatchActionRun]:
        """This account's runs for one action, newest-first (ULID pk).
        Cursor-paginated for the audit CLI and the step page. Pass `watch_id`
        to scope the query to that watch (the runs table denormalizes it), so
        cross-watch isolation holds in the query, not only the caller's guard.

        Filters, each optional:
          - `states`: any of these run states.
          - `finished`: True for runs with a `completed_at` (the one rule
            `completion_ts` keeps), False for the live queue (pending,
            running, a failure still retrying).
          - `completed_*` filters the run's `completed_at` (so only finished
            runs). The query orders by `-id` (the cursor), so it rides the
            `(account_id, action_id, id)` index and `completed_at` is a residual
            filter on that bounded scope.
          - `occurred_*` filters the FEED ITEM's source time
            (`FeedItem.occurred_at`, always set) via a `feed_item_id` subquery.
            NOTE `occurred_at` is only indexed behind (account_id, feed_id), so
            this account-wide window does a residual scan over the account's
            items (bounded by retention)."""
        qs = WatchActionRun.objects.filter(account_id=self.account_id, action_id=action_id)
        if watch_id:
            qs = qs.filter(watch_id=watch_id)
        if states:
            qs = qs.filter(state__in=builtins.list(states))
        if finished is not None:
            qs = qs.filter(completed_at__isnull=not finished)
        qs = apply_run_windows(
            qs,
            account_id=self.account_id,
            completed_since=completed_since,
            completed_until=completed_until,
            occurred_since=occurred_since,
            occurred_until=occurred_until,
        )
        if after:
            qs = qs.filter(id__lt=after)
        return builtins.list(qs.order_by("-id")[:limit])
