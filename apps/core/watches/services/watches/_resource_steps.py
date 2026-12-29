"""`WatchResourceStepsMixin`: the watches with a step that uses a resource
(a saved webhook, a saved OpenBower signal, an LLM connection:
`ActionResource`), read for its Used by, its delete guard and `watch list
--webhook` / `--signal` / `--connection`,
mixed into `WatchService` (which provides `account_id`). Only steps on a
watch that still exists count: one whose watch or path is gone (char
pointers, no cascade) can't be changed, so it never blocks a delete.

Bounded: a page is `limit` watches; their steps are counted in one grouped
query over their paths."""

import builtins
from typing import NamedTuple

from django.db.models import Count, Q, QuerySet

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
        self,
        resource: ActionResource,
        /,
        *,
        after: str | None = None,
        limit: int,
        default_step_kinds: frozenset[str] = frozenset(),
    ) -> ResourceUsedByPage:
        """How many watches have a step that points at `resource`, and a page
        of them, newest first (`after` a watch id), each with how many of its
        steps do. A step of one of `default_step_kinds` that names no
        resource counts too (a step on the default LLM runs on the default). At most four queries."""
        uses = _uses(resource, default_step_kinds)
        watches = self._watches_using(uses)
        # One row past the page proves there is a next one.
        read = builtins.list((watches.filter(id__lt=after) if after else watches)[: limit + 1])
        page = read[:limit]
        next_cursor = str(page[-1].id) if len(read) > limit else None
        counts = self._step_counts(uses, [str(watch.id) for watch in page])
        # A watch whose step moved off the resource since the page was read
        # is left out rather than shown with none.
        rows = [ResourceUseRow(watch, counts[str(watch.id)]) for watch in page if counts.get(str(watch.id))]
        # A first page that holds them all counts itself; reading it first
        # keeps the count from disagreeing with it (as `FeedDeleteOperation._count`).
        if after is None and next_cursor is None:
            return ResourceUsedByPage(len(rows), rows, None)
        return ResourceUsedByPage(max(watches.count(), len(rows)), rows, next_cursor)

    def resource_watches(
        self,
        resource: ActionResource,
        /,
        *,
        after: str | None = None,
        limit: int,
        default_step_kinds: frozenset[str] = frozenset(),
    ) -> builtins.list[Watch]:
        """This account's watches with a step that points at `resource` (or
        runs on it as the default, as `resource_used_by`), newest first, a page at a time
        (`after` a watch id), as `watch list` reads them. A watch counts once,
        however many of its steps do."""
        watches = self._watches_using(_uses(resource, default_step_kinds))
        return builtins.list((watches.filter(id__lt=after) if after else watches)[:limit])

    def _watches_using(self, uses: Q) -> QuerySet[Watch]:
        """The watches with a step that uses it (`uses`), newest first: the
        steps' paths as a subquery of watch ids, so one query whatever the
        page size."""
        paths = WatchAction.objects.filter(uses, account_id=self.account_id).values("path_id")
        watch_ids = WatchPath.objects.filter(account_id=self.account_id, id__in=paths).values("watch_id")
        return Watch.objects.filter(account_id=self.account_id, id__in=watch_ids).order_by("-id")

    def _step_counts(self, uses: Q, watch_ids: builtins.list[str]) -> dict[str, int]:
        """How many steps of each of these watches use it (`uses`): their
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
            WatchAction.objects.filter(uses, account_id=self.account_id, path_id__in=builtins.list(watch_of))
            .order_by()
            .values("path_id")
            .annotate(steps=Count("id"))
        )
        counts: dict[str, int] = {}
        for row in by_path:
            watch_id = watch_of[str(row["path_id"])]
            counts[watch_id] = counts.get(watch_id, 0) + row["steps"]
        return counts


def _uses(resource: ActionResource, default_step_kinds: frozenset[str]) -> Q:
    """The steps that use `resource`: those that point at it, and those of
    one of `default_step_kinds` that point at nothing (`names_no_resource`)."""
    named = Q(resource_kind=resource.kind, resource_id=resource.id)
    if not default_step_kinds:
        return named
    return named | (Q(kind__in=default_step_kinds) & WatchAction.names_no_resource())
