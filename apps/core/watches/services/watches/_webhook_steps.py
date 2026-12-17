"""`WatchWebhookStepsMixin`: the steps that send to a saved webhook, read
for its Used by and its delete guard, mixed into `WatchService` (which
provides `account_id`). Only steps still on a watch count: one whose watch
or path is gone (char pointers, no cascade) can't be named or changed, so it
never blocks a delete.

Bounded: the named steps are a `limit`; their places read the chains of at
most that many paths (each at most `PATH_MAX_ACTIONS` steps)."""

import builtins
from typing import NamedTuple

from openmagpie_schema.watch_enums import SavedResourceKind
from watches.models import Watch, WatchAction, WatchPath


class WebhookStepRow(NamedTuple):
    """A step that sends to a saved webhook: the step, its place in its chain
    (0-based, by chain order) and its watch."""

    step: WatchAction
    rank: int
    watch: Watch


class WatchWebhookStepsMixin:
    account_id: str

    def webhook_steps(self, webhook_id: str, /, *, limit: int) -> tuple[int, builtins.list[WebhookStepRow]]:
        """How many live steps send to `webhook_id`, and the newest `limit`
        with their place and watch. At most five queries."""
        live_paths = WatchPath.objects.filter(
            account_id=self.account_id, watch_id__in=Watch.objects.filter(account_id=self.account_id).values("id")
        )
        rows = WatchAction.objects.filter(
            account_id=self.account_id,
            resource_kind=SavedResourceKind.WEBHOOK,
            resource_id=webhook_id,
            path_id__in=live_paths.values("id"),
        ).order_by("-id")
        named = builtins.list(rows[:limit])
        # A page short of full is all of them; reading it first keeps the two
        # from disagreeing (as `FeedDeleteOperation._count`).
        count = len(named) if len(named) < limit else max(rows.count(), len(named))
        path_ids = {str(row.path_id) for row in named}
        watch_of = dict(live_paths.filter(id__in=path_ids).values_list("id", "watch_id"))
        watches = Watch.objects.filter(account_id=self.account_id).in_bulk({str(w) for w in watch_of.values()})
        place = self._chain_places(path_ids)
        found = [
            WebhookStepRow(step=row, rank=place[str(row.id)], watch=watches[str(watch_of[row.path_id])])
            for row in named
            if row.path_id in watch_of and str(watch_of[row.path_id]) in watches and str(row.id) in place
        ]
        return count, found

    def webhook_watches(self, webhook_id: str, /, *, after: str | None = None, limit: int) -> builtins.list[Watch]:
        """This account's watches with a step that sends to `webhook_id`, newest
        first, a page at a time (`after` a watch id): the steps' paths as a
        subquery of watch ids (the step index), so one query whatever the
        page size. A watch counts once, however many of its steps do."""
        paths = WatchAction.objects.filter(
            account_id=self.account_id, resource_kind=SavedResourceKind.WEBHOOK, resource_id=webhook_id
        ).values("path_id")
        watch_ids = WatchPath.objects.filter(account_id=self.account_id, id__in=paths).values("watch_id")
        qs = Watch.objects.filter(account_id=self.account_id, id__in=watch_ids)
        if after:
            qs = qs.filter(id__lt=after)
        return builtins.list(qs.order_by("-id")[:limit])

    def _chain_places(self, path_ids: set[str]) -> dict[str, int]:
        """Each step's place in its path's chain, by chain order (never a
        stored rank's value), for these paths."""
        places: dict[str, int] = {}
        seen: dict[str, int] = {}
        chain = (
            WatchAction.objects.filter(account_id=self.account_id, path_id__in=path_ids)
            .order_by("path_id", "rank")
            .values_list("id", "path_id")
        )
        for step_id, path_id in chain:
            places[str(step_id)] = seen.get(path_id, 0)
            seen[path_id] = places[str(step_id)] + 1
        return places
