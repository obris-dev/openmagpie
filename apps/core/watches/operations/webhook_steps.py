"""The watches whose steps send to a saved webhook (its Used by), and
deleting one that no step does.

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
from openmagpie_schema.webhooks import WebhookUse, WebhookUsedByResponse
from watches.serializers.watch import watch_list_page
from watches.services import WatchService
from webhooks.models import Webhook
from webhooks.services import WebhookService

# How many of the watches using a webhook Used by's first page names (the
# newest), and how many a refused delete does: enough for a CLI line. The
# counts say the rest.
NAMED_WATCHES = 10
NAMED_IN_REFUSAL = 5
# The most watches a page holds (Used by reads the rest a page at a time).
MAX_WATCHES_PAGE = 100


class WebhookInUseError(Exception):
    """Steps send to the webhook; nothing was deleted. Carries how many
    watches, the newest few (`NAMED_IN_REFUSAL`) with their step counts, and
    the cursor to read the rest."""

    def __init__(self, used: WebhookUsedByResponse) -> None:
        watches = max(used.watch_count, len(used.watches), 1)
        names = "; ".join(_named(use) for use in used.watches)
        if watches > len(used.watches):
            names = f"{names} and {watches - len(used.watches)} more"
        noun = "watch" if watches == 1 else "watches"
        # The steps are what point at a URL, not the watches they're in.
        super().__init__(
            f"Used in {watches} {noun} ({names}). Point the steps that send to it at another webhook "
            "or a URL of their own first."
        )
        self.used = used


def _named(use: WebhookUse) -> str:
    """One watch as a refusal names it: "Hiring watch", or with how many of
    its steps when more than one ("Hiring watch (2 steps)")."""
    return use.watch_name if use.step_count == 1 else f"{use.watch_name} ({use.step_count} steps)"


class WebhookUsedBy:
    """`WebhookUsedBy(account_id, webhook_id).page()`: how many watches have
    a step that sends to the webhook, and a page of them (newest first), each
    with how many of its steps do, as the wire names them."""

    def __init__(self, account_id: str, webhook_id: str) -> None:
        self.account_id = account_id
        self.webhook_id = webhook_id

    @cached_property
    def watch_svc(self) -> WatchService:
        return WatchService(account_id=self.account_id)

    def page(self, limit: int = NAMED_WATCHES, *, after: str | None = None) -> WebhookUsedByResponse:
        page = self.watch_svc.webhook_used_by(self.webhook_id, after=after, limit=limit)
        watches = [
            WebhookUse(watch_id=str(row.watch.id), watch_name=row.watch.name, step_count=row.step_count)
            for row in page.rows
        ]
        return WebhookUsedByResponse(watch_count=page.watch_count, watches=watches, next_cursor=page.next_cursor)

    def watches(self, *, after: str | None, limit: int) -> WatchListResponse:
        """The watches with a step that sends to it, newest first, the watch
        list's page shape (as `FeedWatches.page`), for the CLI's
        `watch list --webhook`."""
        return watch_list_page(
            self.watch_svc.webhook_watches(self.webhook_id, after=after, limit=limit + 1),
            limit=limit,
            feed_ids_by_watch=self.watch_svc.feed_ids_by_watch,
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
            used = WebhookUsedBy(str(locked.account_id), str(locked.id)).page(NAMED_IN_REFUSAL)
            if used.watch_count:
                raise WebhookInUseError(used)
            self.webhook_svc.delete(locked)
