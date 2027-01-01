"""The watches whose steps point at a resource (a saved webhook, a saved
OpenBower signal: `ActionResource`), its Used by, and deleting one that no
step does.

Lives with the steps (it reads them); the app that owns the resource (the
saved webhooks app, the OpenBower integration) calls it from its views, as
it does the test send, so its models and services never import `watches`. A
step records the resource it points at (`WatchAction.resource_kind` and
`resource_id`, a char pointer: no cascade), so a delete is refused here
while any step does, under the resource's row lock (its service's
`lock_for_delete`). A step write locks the resources it points at too
(`WatchActionService.lock_resources`), so a delete and a step pointed at it
at the same moment can't both go through. Each kind's service, lock and
noun are its spec's (`watches.services.watches._resources._KIND_SPECS`).
Mirrors `feeds.operations.delete` (`FeedDeleteOperation`, `FeedWatches`)."""

from __future__ import annotations

from functools import cached_property
from typing import Any

from django.db import transaction

from openmagpie_schema.resource_refusals import ResourceInUseResponse, in_use_response
from openmagpie_schema.resources import ResourceUse, ResourceUsedByResponse
from openmagpie_schema.watch import WatchListResponse
from openmagpie_schema.watch_actions import ActionResource
from openmagpie_schema.watch_enums import ActionResourceKind
from watches.serializers.watch import watch_list_page
from watches.services import (
    WatchService,
    resource_default_step_kinds,
    resource_in_use_fix,
    resource_last_blockers,
    resource_service,
)

# How many of the watches using a resource Used by's first page names (the
# newest), and how many a refused delete does: enough for a CLI line. The
# counts say the rest.
NAMED_WATCHES = 10
NAMED_IN_REFUSAL = 5
# The most watches a page holds (Used by reads the rest a page at a time).
MAX_WATCHES_PAGE = 100


class ResourceInUseError(Exception):
    """Steps point at the resource; nothing was deleted. Carries how many
    watches, the newest few (`NAMED_IN_REFUSAL`) with their step counts, and
    the cursor to read the rest. `fix` says what to do first; `refusal()`
    is the 409 the resource's kind answers (`in_use_response`)."""

    def __init__(self, used: ResourceUsedByResponse, *, kind: ActionResourceKind, fix: str) -> None:
        watches = max(used.watch_count, len(used.watches), 1)
        names = "; ".join(_named(use) for use in used.watches)
        if watches > len(used.watches):
            names = f"{names} and {watches - len(used.watches)} more"
        watches_noun = "watch" if watches == 1 else "watches"
        # The steps are what point at it, not the watches they're in.
        super().__init__(f"Used in {watches} {watches_noun} ({names}). {fix}")
        self.used = used
        self.kind = kind

    def refusal(self) -> ResourceInUseResponse:
        return in_use_response(self.kind, self.used, str(self))


def _named(use: ResourceUse) -> str:
    """One watch as a refusal names it: "Hiring watch", or with how many of
    its steps when more than one ("Hiring watch (2 steps)")."""
    return use.watch_name if use.step_count == 1 else f"{use.watch_name} ({use.step_count} steps)"


class ResourceUsedBy:
    """`ResourceUsedBy(account_id, resource).page()`: how many watches have a
    step that points at the resource, and a page of them (newest first), each
    with how many of its steps do, as the wire names them."""

    def __init__(
        self,
        account_id: str,
        resource: ActionResource,
        *,
        row: Any = None,
        default_step_kinds: frozenset[str] | None = None,
    ) -> None:
        """`row`: the resource's row when the caller holds it (read once);
        `default_step_kinds`: which steps on the default count (None: the
        row's, `resource_default_step_kinds`)."""
        self.account_id = account_id
        self.resource = resource
        self._row = row
        self._default_step_kinds = default_step_kinds

    @cached_property
    def watch_svc(self) -> WatchService:
        return WatchService(account_id=self.account_id)

    @cached_property
    def default_step_kinds(self) -> frozenset[str]:
        """The step kinds that run on it as the default, naming nothing (`resource_default_step_kinds`)."""
        if self._default_step_kinds is not None:
            return self._default_step_kinds
        return resource_default_step_kinds(self.resource, self.account_id, self._row)

    def page(self, limit: int = NAMED_WATCHES, *, after: str | None = None) -> ResourceUsedByResponse:
        page = self.watch_svc.resource_used_by(
            self.resource, after=after, limit=limit, default_step_kinds=self.default_step_kinds
        )
        watches = [
            ResourceUse(watch_id=str(row.watch.id), watch_name=row.watch.name, step_count=row.step_count)
            for row in page.rows
        ]
        return ResourceUsedByResponse(watch_count=page.watch_count, watches=watches, next_cursor=page.next_cursor)

    def watches(self, *, after: str | None, limit: int) -> WatchListResponse:
        """The watches with a step that points at it, newest first, the watch
        list's page shape (as `FeedWatches.page`), for the CLI's
        `watch list --webhook` / `--signal`."""
        return watch_list_page(
            self.watch_svc.resource_watches(
                self.resource, after=after, limit=limit + 1, default_step_kinds=self.default_step_kinds
            ),
            limit=limit,
            feed_ids_by_watch=self.watch_svc.feed_ids_by_watch,
        )


class ResourceDeleteOperation:
    """`ResourceDeleteOperation(account_id, resource).run()`: refuse with
    `ResourceInUseError` while a step names it, or, for the account's last
    one of a kind steps use as the default, while steps run on it as the
    default (`resource_last_blockers`); else delete it through its kind's
    service, whose own rules still apply (the default with others left is
    refused there: making another the default moves its steps). Judged on
    the row under its lock. One already deleted (a second request racing
    the first) is a no-op."""

    def __init__(self, account_id: str, resource: ActionResource) -> None:
        self.account_id = account_id
        self.resource = resource

    def run(self) -> None:
        service = resource_service(self.resource.kind, self.account_id)
        with transaction.atomic():
            locked = service.lock_for_delete(self.resource.id)
            if locked is None:
                return  # a delete that got here first already did it
            named = ResourceUsedBy(self.account_id, self.resource, default_step_kinds=frozenset())
            if (used := named.page(NAMED_IN_REFUSAL)).watch_count:
                raise ResourceInUseError(used, kind=self.resource.kind, fix=resource_in_use_fix(self.resource.kind))
            if blockers := resource_last_blockers(self.resource, self.account_id, locked):
                kinds, fix = blockers
                on_default = ResourceUsedBy(self.account_id, self.resource, default_step_kinds=kinds)
                if (used := on_default.page(NAMED_IN_REFUSAL)).watch_count:
                    raise ResourceInUseError(used, kind=self.resource.kind, fix=fix)
            service.delete(locked)
