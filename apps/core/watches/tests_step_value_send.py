"""A delivery sends the step values its map names, read off those steps' runs
for the items it's sending: ONE query per send (the batch's items, only the
mapped steps), none when the map names no step. A value whose step has no
finished run for the item goes out null, with the reason on the run's
result; one the step ran and left empty is sent as it is."""

from typing import Any

import ulid
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.services import UserProfileService
from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, FeedItem
from openmagpie_schema.watch_actions import LogConfig, MissingReason, MissingValue, StepValue, WebhookConfig
from openmagpie_schema.watch_enums import DeliveryCadence
from watches.actions._values import tally
from watches.actions.log import LogAction
from watches.actions.webhook import _build_payload
from watches.models import WatchAction, WatchActionRun
from watches.operations.run_inputs import RunItem, build_run_inputs, within_bytes
from watches.services.delivery_values import DeliveryValuesService

URL = "https://h.example.com/x"


class StepValueSendTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="stepvaluesend@example.com", password="Str0ng-Passw0rd!").run()
        profile = UserProfileService.Global.primary_for_user(user_id=str(user.id))
        assert profile is not None
        self.account_id = str(profile.account_id)
        self.watch_id = ulid.ulid()
        self.path_id = ulid.ulid()
        self.feed = Feed.objects.create(account_id=self.account_id, user_id=ulid.ulid(), kind="rss", name="f")
        fields = [{"name": "company", "description": "c"}, {"name": "role", "description": "r"}]
        self.extract = self._step("extract", {"fields": fields}, rank=0)

    def _step(self, kind: str, config: dict[str, Any], *, rank: int) -> WatchAction:
        return WatchAction.objects.create(
            account_id=self.account_id, path_id=self.path_id, kind=kind, config=config, rank=rank
        )

    def _feed_item(self, title: str) -> FeedItem:
        return FeedItem.objects.create(
            account_id=self.account_id,
            feed_id=self.feed.id,
            source_kind="rss",
            external_id=title,
            occurred_at=timezone.now(),
            data={"title": title},
        )

    def _run(self, step: WatchAction, feed_item: FeedItem, *, state: str = "succeeded", result: Any = None):
        return WatchActionRun.objects.create(
            account_id=self.account_id,
            watch_id=self.watch_id,
            action_id=step.id,
            kind=step.kind,
            feed_item_id=feed_item.id,
            state=state,
            scheduled_at=timezone.now(),
            result=result or {},
        )

    def _webhook(self, fields: dict[str, Any]) -> WatchAction:
        return self._step("webhook", {"url": URL, "fields": fields}, rank=1)

    def _run_items(self, delivery: WatchAction, feed_items: list[FeedItem]) -> list[RunItem]:
        """The delivery's queued run for each feed item, as a send holds them."""
        return [
            RunItem(run=self._run(delivery, feed_item, state="pending"), feed_item=feed_item)
            for feed_item in feed_items
        ]

    def _values_for(self, delivery: WatchAction, run_items: list[RunItem]):
        """What each item of this send carries: the service the drain and flush call."""
        return DeliveryValuesService(account_id=self.account_id).for_send(
            delivery, watch_id=self.watch_id, feed_items=[run_item.feed_item for run_item in run_items]
        )

    def _extracted(self, feed_item: FeedItem, values: dict[str, str]) -> None:
        self._run(self.extract, feed_item, result={"extracted": values, "status": "complete"})

    def test_a_send_reads_the_mapped_steps_runs_in_one_query_and_sends_them(self) -> None:
        webhook = self._webhook({"title": "title", "who": {"step": str(self.extract.id), "field": "company"}})
        feed_items = [self._feed_item("a"), self._feed_item("b"), self._feed_item("c")]
        for feed_item, company in zip(feed_items, ["Acme", "Beta", ""], strict=True):
            self._extracted(feed_item, {"company": company, "role": "x"})
        run_items = self._run_items(webhook, feed_items)
        with CaptureQueriesContext(connection) as queries:
            values = self._values_for(webhook, run_items)
        self.assertEqual(len(queries), 1)
        items, context = build_run_inputs(
            run_items, watch_id=self.watch_id, delivery=DeliveryCadence.DIGEST, values=values
        )
        config = WebhookConfig.model_validate(webhook.config)
        sent = [entry.item for entry in _build_payload(webhook, config, items, context).items]
        # In the batch's order; an empty extracted value is a real answer, sent as is.
        self.assertEqual(
            sent, [{"title": "a", "who": "Acme"}, {"title": "b", "who": "Beta"}, {"title": "c", "who": ""}]
        )
        self.assertEqual([m for it in items for m in it.missing], [])

    def test_no_query_when_the_map_names_no_step(self) -> None:
        webhook = self._webhook({"title": "title"})
        run_items = self._run_items(webhook, [self._feed_item("a")])
        with CaptureQueriesContext(connection) as queries:
            self._values_for(webhook, run_items)
        self.assertEqual(len(queries), 0)

    def test_a_value_with_no_finished_run_goes_out_null_with_why(self) -> None:
        webhook = self._webhook({"who": {"step": str(self.extract.id), "field": "company"}})
        not_run, waiting, failed, added_since = (self._feed_item(t) for t in ["n", "w", "f", "a"])
        self._run(self.extract, waiting, state="pending")
        self._run(self.extract, failed, state="errored")
        self._extracted(added_since, {"role": "x"})  # ran before `company` was a field
        run_items = self._run_items(webhook, [not_run, waiting, failed, added_since])
        items, _ = build_run_inputs(
            run_items,
            watch_id=self.watch_id,
            delivery=DeliveryCadence.DIGEST,
            values=self._values_for(webhook, run_items),
        )
        self.assertEqual([item.values for item in items], [{"who": None}] * 4)
        step = str(self.extract.id)
        # Tallied per value and reason, so a big digest's result stays small.
        self.assertEqual(
            tally(items),
            [
                MissingValue(key="who", step=step, field="company", reason=MissingReason.NOT_RUN, items=2),
                MissingValue(key="who", step=step, field="company", reason=MissingReason.FAILED),
                MissingValue(key="who", step=step, field="company", reason=MissingReason.NO_VALUE),
            ],
        )

    def test_the_log_records_what_it_went_without(self) -> None:
        log = self._step("log", {"fields": {"who": {"step": str(self.extract.id), "field": "company"}}}, rank=1)
        run_items = self._run_items(log, [self._feed_item("a")])
        items, context = build_run_inputs(
            run_items,
            watch_id=self.watch_id,
            delivery=DeliveryCadence.INSTANT,
            values=self._values_for(log, run_items),
        )
        result = LogAction().run(log, items=items, context=context).result
        self.assertEqual(result["missing"][0]["reason"], "not_run")
        self.assertEqual(
            LogConfig.model_validate(log.config).fields["who"], StepValue(step=str(self.extract.id), field="company")
        )

    def test_a_slices_byte_budget_counts_the_step_values(self) -> None:
        webhook = self._webhook({"who": {"step": str(self.extract.id), "field": "company"}})
        feed_items = [self._feed_item("a"), self._feed_item("b")]
        for feed_item in feed_items:
            self._extracted(feed_item, {"company": "x" * 200})
        run_items = self._run_items(webhook, feed_items)
        values = self._values_for(webhook, run_items)
        # Room for both items' own data, but not with their step values too.
        self.assertEqual(len(within_bytes(run_items, 150)), 2)
        self.assertEqual(len(within_bytes(run_items, 150, values)), 1)
        self.assertEqual(len(within_bytes(run_items, 600, values)), 2)
