"""`WatchResourceStepsMixin`: the watches with a step that points at a
resource (a saved webhook, a saved OpenBower signal: `ActionResource`), read
for its Used by, its delete guard and `watch list --webhook` / `--signal`,
mixed into `WatchService` (which provides `account_id`). Only steps on a
watch that still exists count: one whose watch or path is gone (char
pointers, no cascade) can't be changed, so it never blocks a delete.

Bounded: a page is `limit` watches; their steps are counted in one grouped
query over their paths."""

import builtins
from typing import NamedTuple

from django.db.models import Count, QuerySet

from openmagpie_schema.watch_actions import ActionResource
from watches.models import Watch, WatchAction, WatchPath


class ResourceUseRow(NamedTuple):
    """A watch with a step that points at a resource, and how many of its
    steps do."""

    watch: Watch
    step_count: int


class ResourceUsedByPage(NamedTuple):
    """A page of the watches using a resource: how many in all, the page's
    rows (newest first), and the cursor for the next page (None on the
    last)."""

    watch_count: int
    rows: builtins.list[ResourceUseRow]
    next_cursor: str | None


class WatchResourceStepsMixin:
    account_id: str

    def resource_used_by(
        self, resource: ActionResource, /, *, after: str | None = None, limit: int
    ) -> ResourceUsedByPage:
        """How many watches have a step that points at `resource`, and a page
        of them, newest first (`after` a watch id), each with how many of its
        steps do. At most four queries."""
        watches = self._watches_using(resource)
        # One row past the page proves there is a next one.
        read = builtins.list((watches.filter(id__lt=after) if after else watches)[: limit + 1])
        page = read[:limit]
        next_cursor = str(page[-1].id) if len(read) > limit else None
        counts = self._step_counts(resource, [str(watch.id) for watch in page])
        # A watch whose step moved off the resource since the page was read
        # is left out rather than shown with none.
        rows = [ResourceUseRow(watch, counts[str(watch.id)]) for watch in page if counts.get(str(watch.id))]
        # A first page that holds them all counts itself; reading it first
        # keeps the count from disagreeing with it (as `FeedDeleteOperation._count`).
        if after is None and next_cursor is None:
            return ResourceUsedByPage(len(rows), rows, None)
        return ResourceUsedByPage(max(watches.count(), len(rows)), rows, next_cursor)

    def resource_watches(
        self, resource: ActionResource, /, *, after: str | None = None, limit: int
    ) -> builtins.list[Watch]:
        """This account's watches with a step that points at `resource`, newest
        first, a page at a time (`after` a watch id), as `watch list` reads
        them. A watch counts once, however many of its steps do."""
        watches = self._watches_using(resource)
        return builtins.list((watches.filter(id__lt=after) if after else watches)[:limit])

    def _watches_using(self, resource: ActionResource) -> QuerySet[Watch]:
        """The watches with a step that points at `resource`, newest first:
        the steps' paths as a subquery of watch ids (the step index), so one
        query whatever the page size."""
        paths = WatchAction.objects.filter(
            account_id=self.account_id, resource_kind=resource.kind, resource_id=resource.id
        ).values("path_id")
        watch_ids = WatchPath.objects.filter(account_id=self.account_id, id__in=paths).values("watch_id")
        return Watch.objects.filter(account_id=self.account_id, id__in=watch_ids).order_by("-id")

    def _step_counts(self, resource: ActionResource, watch_ids: builtins.list[str]) -> dict[str, int]:
        """How many steps of each of these watches point at `resource`: their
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
                resource_kind=resource.kind,
                resource_id=resource.id,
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
