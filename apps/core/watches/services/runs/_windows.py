"""The run windows: the two independent `[since, until)` bounds a run read can
take. Shared by the run list (`RunListingMixin.list_for_action`, the activity
and export read) and the backfill's source selection (`BackfillSelectMixin`),
so the occurred-subquery logic lives in one place and neither mixin depends
on the other."""

from __future__ import annotations

from datetime import datetime

from feeds.services import FeedItemService


def apply_run_windows(
    qs,
    /,
    *,
    account_id: str,
    completed_since: datetime | None = None,
    completed_until: datetime | None = None,
    occurred_since: datetime | None = None,
    occurred_until: datetime | None = None,
):
    """Bound a run queryset by `completed_*` on the run's `completed_at`
    (indexed residual) and `occurred_*` on the FEED ITEM's source time, via an
    `EXISTS` on the run's item owned by `FeedItemService` (feed_item_id is a
    plain CharField, no ORM relation): one primary-key lookup per run read, so
    the cost follows the runs, never the account's items. NULL `occurred_at`
    fails the bound -> excluded. `account_id` scopes the item lookup to the
    caller's account."""
    if completed_since is not None:
        qs = qs.filter(completed_at__gte=completed_since)
    if completed_until is not None:
        qs = qs.filter(completed_at__lt=completed_until)
    if occurred_since is not None or occurred_until is not None:
        qs = qs.filter(
            FeedItemService(account_id=account_id).occurred_in_window(since=occurred_since, until=occurred_until)
        )
    return qs
