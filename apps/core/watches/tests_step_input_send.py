"""When a step runs, its inputs are read for each item: the item's fields it
names, and other steps' outputs off those steps' runs for the items, in ONE
query per run (only the steps its map names), none when it names none. An
output whose step has no finished run for the item is None, with the reason
on the run's result; one the step ran and left empty is sent as it is. An
empty map takes the item as it is."""

from typing import Any
from unittest import mock

import ulid
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.services import UserProfileService
from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, FeedItem
from openmagpie_schema.watch_actions import ExtractConfig, MissingInput, MissingReason
from openmagpie_schema.watch_enums import DeliveryCadence
from watches.actions.webhook import build_payload
from watches.models import WatchAction, WatchActionRun
from watches.operations.run_args import build_run_args, within_bytes
from watches.services.step_inputs import RunInputs, StepInputsService

URL = "https://h.example.com/x"


class StepInputRunTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="stepinputsend@example.com", password="Str0ng-Passw0rd!").run()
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

    def _extracted(self, feed_item: FeedItem, values: dict[str, str]) -> None:
        self._run(self.extract, feed_item, result={"extracted": values, "status": "complete"})

    def _company(self) -> dict[str, str]:
        return {"step": str(self.extract.id), "field": "company"}

    def _pairs(self, step: WatchAction, feed_items: list[FeedItem]) -> list[tuple[WatchActionRun, FeedItem]]:
        """The step's queued run for each item, as a run holds them."""
        return [(self._run(step, feed_item, state="pending"), feed_item) for feed_item in feed_items]

    def _for_run(self, step: WatchAction, feed_items: list[FeedItem]) -> RunInputs:
        """What the drain and the flush ask for before a run."""
        return StepInputsService(account_id=self.account_id).for_run(
            step, watch_id=self.watch_id, feed_items=feed_items
        )

    def test_a_run_reads_the_named_steps_outputs_in_one_query(self) -> None:
        webhook = self._step("webhook", {"url": URL, "fields": {"title": "title", "who": self._company()}}, rank=1)
        feed_items = [self._feed_item("a"), self._feed_item("b"), self._feed_item("c")]
        for feed_item, company in zip(feed_items, ["Acme", "Beta", ""], strict=True):
            self._extracted(feed_item, {"company": company, "role": "x"})
        with CaptureQueriesContext(connection) as queries:
            inputs = self._for_run(webhook, feed_items)
        self.assertEqual(len(queries), 1)
        items, context = build_run_args(
            self._pairs(webhook, feed_items),
            watch_id=self.watch_id,
            delivery=DeliveryCadence.DIGEST,
            step_inputs=inputs,
        )
        sent = [entry.item for entry in build_payload(webhook, items, context).items]
        # In the batch's order; an empty extracted value is a real answer, sent as is.
        self.assertEqual(
            sent, [{"title": "a", "who": "Acme"}, {"title": "b", "who": "Beta"}, {"title": "c", "who": ""}]
        )
        self.assertEqual([one.missing for one in inputs.values()], [[], [], []])

    def test_no_query_when_the_map_takes_no_step_output(self) -> None:
        webhook = self._step("webhook", {"url": URL, "fields": {"title": "title"}}, rank=1)
        feed_items = [self._feed_item("a")]
        with CaptureQueriesContext(connection) as queries:
            inputs = self._for_run(webhook, feed_items)
        self.assertEqual(len(queries), 0)
        self.assertEqual([one.inputs for one in inputs.values()], [{"title": "a"}])

    def test_an_empty_map_takes_the_item_as_it_is(self) -> None:
        webhook = self._step("webhook", {"url": URL}, rank=1)
        feed_item = self._feed_item("a")
        self.assertEqual(self._for_run(webhook, [feed_item])[str(feed_item.id)].inputs, {"title": "a"})

    def test_an_output_with_no_finished_run_is_none_with_why(self) -> None:
        webhook = self._step("webhook", {"url": URL, "fields": {"who": self._company()}}, rank=1)
        not_run, waiting, failed, added_since = (self._feed_item(t) for t in ["n", "w", "f", "a"])
        self._run(self.extract, waiting, state="pending")
        self._run(self.extract, failed, state="errored")
        self._extracted(added_since, {"role": "x"})  # ran before `company` was a field
        feed_items = [not_run, waiting, failed, added_since]
        inputs = self._for_run(webhook, feed_items)
        self.assertEqual([inputs[str(item.id)].inputs for item in feed_items], [{"who": None}] * 4)
        # Each item's own: why its value is None.
        step = str(self.extract.id)
        self.assertEqual(
            [inputs[str(item.id)].missing for item in feed_items],
            [
                [MissingInput(key="who", step=step, field="company", reason=reason)]
                for reason in (
                    MissingReason.NOT_RUN,
                    MissingReason.NOT_RUN,
                    MissingReason.FAILED,
                    MissingReason.NO_VALUE,
                )
            ],
        )

    def test_an_unreadable_result_costs_only_its_own_input(self) -> None:
        webhook = self._step("webhook", {"url": URL, "fields": {"who": self._company()}}, rank=1)
        broken, fine = self._feed_item("b"), self._feed_item("f")
        # Its values themselves unreadable (a field that isn't text); another result
        # field this version can't read (a newer status) wouldn't hide them.
        self._run(self.extract, broken, result={"extracted": {"company": ["Acme"]}, "status": "complete"})
        self._extracted(fine, {"company": "Beta"})
        inputs = self._for_run(webhook, [broken, fine])  # never raises out of the run
        self.assertEqual(inputs[str(broken.id)].inputs, {"who": None})
        self.assertEqual(inputs[str(broken.id)].missing[0].reason, MissingReason.UNREADABLE)
        self.assertEqual(inputs[str(fine.id)].inputs, {"who": "Beta"})

    def test_a_finished_run_of_a_kind_no_longer_registered_is_unreadable(self) -> None:
        webhook = self._step("webhook", {"url": URL, "fields": {"who": self._company()}}, rank=1)
        feed_item = self._feed_item("a")
        run = self._run(self.extract, feed_item, result={"extracted": {"company": "Acme"}, "status": "complete"})
        WatchActionRun.objects.filter(id=run.id).update(kind="a_kind_since_removed")
        reason = self._for_run(webhook, [feed_item])[str(feed_item.id)].missing[0].reason
        self.assertEqual(reason, MissingReason.UNREADABLE)

    def test_a_kinds_output_hook_that_raises_costs_only_its_input(self) -> None:
        # A plugin kind's `output_values` with a bug: it must not escape before the
        # taking step's own error handling (a digest window would stall on it).
        webhook = self._step("webhook", {"url": URL, "fields": {"who": self._company()}}, rank=1)
        feed_item = self._feed_item("a")
        self._run(self.extract, feed_item, result={"extracted": {"company": "Acme"}, "status": "complete"})
        with mock.patch.object(ExtractConfig, "output_values", side_effect=AttributeError("plugin bug")):
            reason = self._for_run(webhook, [feed_item])[str(feed_item.id)].missing[0].reason
        self.assertEqual(reason, MissingReason.UNREADABLE)

    def test_an_item_without_inputs_raises_rather_than_sending_nothing(self) -> None:
        webhook = self._step("webhook", {"url": URL}, rank=1)
        feed_items = [self._feed_item("a")]
        with self.assertRaises(KeyError):
            build_run_args(
                self._pairs(webhook, feed_items),
                watch_id=self.watch_id,
                delivery=DeliveryCadence.INSTANT,
                step_inputs={},
            )

    def test_a_slices_byte_budget_counts_what_is_sent(self) -> None:
        webhook = self._step("webhook", {"url": URL, "fields": {"who": self._company()}}, rank=1)
        feed_items = [self._feed_item("a"), self._feed_item("b")]
        for feed_item in feed_items:
            self._extracted(feed_item, {"company": "x" * 200})
        pairs = self._pairs(webhook, feed_items)
        inputs = self._for_run(webhook, feed_items)
        # Room for both items' own data, but not for what they send.
        # As an empty map sends them: the items' own data.
        whole = self._for_run(self._step("webhook", {"url": URL}, rank=2), feed_items)
        self.assertEqual(len(within_bytes(pairs, 150, whole)), 2)
        self.assertEqual(len(within_bytes(pairs, 150, inputs)), 1)
        self.assertEqual(len(within_bytes(pairs, 600, inputs)), 2)
