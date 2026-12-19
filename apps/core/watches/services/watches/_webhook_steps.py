"""`WatchWebhookStepsMixin`: the watches with a step that sends to a saved
webhook, read for its Used by, its delete guard and `watch list --webhook`,
mixed into `WatchService` (which provides `account_id`). Only steps on a
watch that still exists count: one whose watch or path is gone (char
pointers, no cascade) can't be changed, so it never blocks a delete.

Bounded: a page is `limit` watches; their steps are counted in one grouped
query over their paths."""

import builtins
from typing import NamedTuple

from django.db.models import Count, QuerySet

from openmagpie_schema.watch_enums import ActionResourceKind
from watches.models import Watch, WatchAction, WatchPath


class WebhookUseRow(NamedTuple):
    """A watch with a step that sends to a saved webhook, and how many of
    its steps do."""

    watch: Watch
    step_count: int


class WebhookUsedByPage(NamedTuple):
    """A page of the watches using a saved webhook: how many in all, the
    page's rows (newest first), and the cursor for the next page (None on
    the last)."""

    watch_count: int
    rows: builtins.list[WebhookUseRow]
    next_cursor: str | None


class WatchWebhookStepsMixin:
    account_id: str

    def webhook_used_by(self, webhook_id: str, /, *, after: str | None = None, limit: int) -> WebhookUsedByPage:
        """How many watches have a step that sends to `webhook_id`, and a page
        of them, newest first (`after` a watch id), each with how many of its
        steps do. At most four queries."""
        watches = self._watches_using(webhook_id)
        # One row past the page proves there is a next one.
        read = builtins.list((watches.filter(id__lt=after) if after else watches)[: limit + 1])
        page = read[:limit]
        next_cursor = str(page[-1].id) if len(read) > limit else None
        counts = self._step_counts(webhook_id, [str(watch.id) for watch in page])
        # A watch whose step moved off the webhook since the page was read
        # is left out rather than shown with none.
        rows = [WebhookUseRow(watch, counts[str(watch.id)]) for watch in page if counts.get(str(watch.id))]
        # A first page that holds them all counts itself; reading it first
        # keeps the count from disagreeing with it (as `FeedDeleteOperation._count`).
        if after is None and next_cursor is None:
            return WebhookUsedByPage(len(rows), rows, None)
        return WebhookUsedByPage(max(watches.count(), len(rows)), rows, next_cursor)

    def webhook_watches(self, webhook_id: str, /, *, after: str | None = None, limit: int) -> builtins.list[Watch]:
        """This account's watches with a step that sends to `webhook_id`, newest
        first, a page at a time (`after` a watch id), as `watch list` reads
        them. A watch counts once, however many of its steps do."""
        watches = self._watches_using(webhook_id)
        return builtins.list((watches.filter(id__lt=after) if after else watches)[:limit])

    def _watches_using(self, webhook_id: str) -> QuerySet[Watch]:
        """The watches with a step that sends to `webhook_id`, newest first:
        the steps' paths as a subquery of watch ids (the step index), so one
        query whatever the page size."""
        paths = WatchAction.objects.filter(
            account_id=self.account_id, resource_kind=ActionResourceKind.WEBHOOK, resource_id=webhook_id
        ).values("path_id")
        watch_ids = WatchPath.objects.filter(account_id=self.account_id, id__in=paths).values("watch_id")
        return Watch.objects.filter(account_id=self.account_id, id__in=watch_ids).order_by("-id")

    def _step_counts(self, webhook_id: str, watch_ids: builtins.list[str]) -> dict[str, int]:
        """How many steps of each of these watches send to `webhook_id`: their
        paths, then the steps counted by path in one grouped query."""
        if not watch_ids:
            return {}
        watch_of = {
            str(path_id): str(watch_id)
            for path_id, watch_id in WatchPath.objects.filter(
                account_id=self.account_id, watch_id__in=watch_ids
            ).values_list("id", "watch_id")
        }
        by_path = (
            WatchAction.objects.filter(
                account_id=self.account_id,
                resource_kind=ActionResourceKind.WEBHOOK,
                resource_id=webhook_id,
                path_id__in=builtins.list(watch_of),
            )
            .order_by()
            .values("path_id")
            .annotate(steps=Count("id"))
        )
        counts: dict[str, int] = {}
        for row in by_path:
            watch_id = watch_of[str(row["path_id"])]
            counts[watch_id] = counts.get(watch_id, 0) + row["steps"]
        return counts
