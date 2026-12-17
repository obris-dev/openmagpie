"""The steps that send to a saved webhook, and deleting one that none do.

Lives with the steps (it reads them); the saved webhooks app calls it from
its views, as it does the test send, so its models and services never import
`watches`. A step records the webhook it uses (`WatchAction.resource_kind`
and `resource_id`, a char pointer: no cascade), so a delete is refused here while any step does,
under the webhook's row lock (`WebhookService.lock_for_delete`). A step write locks the
webhooks it sends to too (`WatchActionService.lock_resources`), so a delete and
a step pointed at it at the same moment can't both go through. Mirrors
`feeds.operations.delete` (`FeedDeleteOperation`, `FeedWatches`)."""

from __future__ import annotations

from functools import cached_property

from django.db import transaction

from openmagpie_schema.watch import WatchListResponse
from openmagpie_schema.webhooks import WebhookStep
from watches.serializers import watch_list_page
from watches.services import WatchService
from webhooks.models import Webhook
from webhooks.services import WebhookService

# How many of a webhook's steps a read or a refusal names (the newest): the
# count says the rest.
NAMED_STEPS = 10


class WebhookInUseError(Exception):
    """Steps send to the webhook; nothing was deleted. Carries how many and
    the newest few (`NAMED_STEPS`)."""

    def __init__(self, count: int, steps: list[WebhookStep]) -> None:
        names = "; ".join(f"{step.watch_name}, step {step.rank + 1}" for step in steps)
        if count > len(steps):
            names = f"{names} and {count - len(steps)} more"
        noun, them = ("step", "it") if count == 1 else ("steps", "them")
        super().__init__(f"Used by {count} {noun} ({names}). Point {them} at another webhook first.")
        self.count = count
        self.steps = steps


class WebhookSteps:
    """`WebhookSteps(account_id, webhook_id).newest()`: how many steps send to
    the webhook and the newest few, as the wire names them."""

    def __init__(self, account_id: str, webhook_id: str) -> None:
        self.account_id = account_id
        self.webhook_id = webhook_id

    def newest(self, limit: int = NAMED_STEPS) -> tuple[int, list[WebhookStep]]:
        count, rows = WatchService(account_id=self.account_id).webhook_steps(self.webhook_id, limit=limit)
        return count, [
            WebhookStep(id=str(row.step.id), rank=row.rank, watch_id=str(row.watch.id), watch_name=row.watch.name)
            for row in rows
        ]

    def watches(self, *, after: str | None, limit: int) -> WatchListResponse:
        """The watches with a step that sends to it, newest first, the watch
        list's page shape (as `FeedWatches.page`): all of them, where
        `newest` names the first few steps."""
        watch_svc = WatchService(account_id=self.account_id)
        return watch_list_page(
            watch_svc.webhook_watches(self.webhook_id, after=after, limit=limit + 1),
            limit=limit,
            feed_ids_by_watch=watch_svc.feed_ids_by_watch,
        )


class WebhookDeleteOperation:
    """`WebhookDeleteOperation(webhook).run()`: refuse with `WebhookInUseError`
    while a step sends to it, else delete it. One already deleted (a second
    request racing the first) is a no-op."""

    def __init__(self, webhook: Webhook) -> None:
        self.webhook = webhook

    @cached_property
    def webhook_svc(self) -> WebhookService:
        return WebhookService(account_id=str(self.webhook.account_id))

    def run(self) -> None:
        with transaction.atomic():
            locked = self.webhook_svc.lock_for_delete(str(self.webhook.id))
            if locked is None:
                return  # a delete that got here first already did it
            count, steps = WebhookSteps(str(locked.account_id), str(locked.id)).newest()
            if count:
                raise WebhookInUseError(count, steps)
            self.webhook_svc.delete(locked)
