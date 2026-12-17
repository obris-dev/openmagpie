"""One run in full: `GET /v1/action-activity/<activity_id>`, the detail a
run's drawer and `magpie activity get` read. Split from `views/audit.py` (the
run and delivery logs, the watch summary) to keep each module under the
length cap: this one joins a single run to its post, feed, step, journey and,
for a delivery step, its latest attempt with what it sent for the post.
"""

from __future__ import annotations

from rest_framework.response import Response

from accounts.api import AccountScopedAPIView
from feeds.models import Feed, FeedItem
from feeds.services import FeedItemService, FeedService

from ..api import WatchActionRunNotFound, WatchSvcMixin
from ..delivered_item import delivered_item_reader_for
from ..models import Watch, WatchAction, WatchActionDelivery, WatchActionRun
from ..serializers.audit import watch_action_run_view, watch_action_run_wire


class ActionActivityDetailView(WatchSvcMixin, AccountScopedAPIView):
    """GET /v1/action-activity/<activity_id>: one run ("activity entry") in full,
    with the item it judged, that item's feed, the action it ran, the post's
    journey through the watch, and (a delivery step's) its latest attempt with
    what it sent for this post, joined for the reader. Addressed by the
    run's own (globally unique) ULID, account-scoped; the list (lean rows)
    lives under the action at /v1/actions/<id>/activity."""

    def get(self, request, activity_id: str):
        try:
            run = self.run_svc.get(activity_id)
        except WatchActionRun.DoesNotExist as exc:
            raise WatchActionRunNotFound(activity_id) from exc
        if watch_action_run_wire(run) is None:
            # An orphan whose kind can't be typed (the migration removes these):
            # unrenderable, so absent rather than a 500, before any join is read.
            raise WatchActionRunNotFound(activity_id)
        # Join the judged item, its feed, and the action, each best-effort: a
        # pruned item (and thus its feed) is simply absent, as is a removed
        # action. The run row always renders by its own ids regardless.
        try:
            feed_item: FeedItem | None = FeedItemService(account_id=request.account_id).get(str(run.feed_item_id))
        except FeedItem.DoesNotExist:
            feed_item = None
        feed: Feed | None = None
        if feed_item is not None:
            try:
                feed = FeedService(account_id=request.account_id).get(str(feed_item.feed_id))
            except Feed.DoesNotExist:
                feed = None
        chain = self._chain(run)
        # The body only when something will read it (a kind whose body we can
        # read); otherwise the attempt alone, its body left out.
        reads_body = delivered_item_reader_for(str(run.kind)) is not None
        delivery = self._delivery(run, with_body=reads_body)
        action = self._action(run, chain)
        view = watch_action_run_view(
            run,
            feed_item=feed_item,
            feed=feed,
            action=action,
            journey=self._journey(run, chain),
            delivery=delivery,
        )
        if view is None:  # typed above; kept so a None can never reach the response
            raise WatchActionRunNotFound(activity_id)
        return Response(view.model_dump(mode="json"))

    def _delivery(self, run: WatchActionRun, *, with_body: bool) -> WatchActionDelivery | None:
        """The run's latest delivery attempt, with the body it sent when asked
        (none for a run that hasn't delivered, or once the attempt is gone)."""
        if not run.delivery_id:
            return None
        try:
            return self.delivery_svc.get(str(run.delivery_id), with_body=with_body)
        except WatchActionDelivery.DoesNotExist:
            return None

    def _chain(self, run: WatchActionRun) -> list[WatchAction]:
        """The run's watch's chain as it is now (two queries: the watch, its
        steps); empty when the watch is gone."""
        try:
            watch = self.watch_svc.get(str(run.watch_id))
        except Watch.DoesNotExist:
            return []
        return self.watch_svc.initial_actions(watch)

    def _action(self, run: WatchActionRun, chain: list[WatchAction]) -> WatchAction | None:
        """The step the run belongs to: from the chain already read, else (a
        step since removed from it) its own read; None once it's gone."""
        for action in chain:
            if str(action.id) == str(run.action_id):
                return action
        try:
            return self.action_svc.get(str(run.action_id))
        except WatchAction.DoesNotExist:
            return None

    def _journey(self, run: WatchActionRun, chain: list[WatchAction]) -> list[tuple[str, WatchActionRun | None]]:
        """The post's way through the watch: each step of the chain, with the
        same post's run there (None for a step it never reached; a run whose
        step was removed isn't in it). One query, whatever the chain's length."""
        step_ids = [str(action.id) for action in chain]
        if not step_ids:
            return []
        runs = self.run_svc.for_item(str(run.feed_item_id), watch_id=str(run.watch_id), action_ids=step_ids)
        # The opened run as read above, not its second read: one snapshot, so
        # its journey row can't disagree with the run the detail describes.
        runs[str(run.action_id)] = run
        return [(step_id, runs.get(step_id)) for step_id in step_ids]
