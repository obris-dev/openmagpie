"""A step's inputs through the real run path: the drain (one item) and the
digest flush (a batch) read the named steps' outputs and hand them to the
step, and each run records what its own item went without (`missing`), never
the batch's."""

from datetime import timedelta
from typing import Any
from unittest import mock

import ulid
from django.test import TestCase
from django.utils import timezone

from feeds.models import FeedItem
from openmagpie_schema.watch import build_watch_action_input
from watches.models import Watch, WatchAction, WatchActionDigestWindow, WatchActionRun
from watches.operations.digest_flush import WatchDigestFlushOperation
from watches.operations.drain import WatchDrainOperation
from watches.services import WatchActionRunService, WatchActionService, WatchService

FIELDS = [{"name": "company", "description": "c"}]


class StepInputRunPathTests(TestCase):
    def setUp(self) -> None:
        self.account_id = ulid.ulid()
        self.now = timezone.now()
        self.run_svc = WatchActionRunService(account_id=self.account_id)
        self.watch: Watch = WatchService(account_id=self.account_id).create(
            user_id=ulid.ulid(),
            name="w",
            feed_ids=[],
            actions=[build_watch_action_input(kind="extract", config={"fields": FIELDS})],
        )
        self.extract = WatchAction.objects.get(path_id=self.watch.initial_path_id)

    def _log(self, **cadence: Any) -> WatchAction:
        """A log step after the extract, logging the extract's `company` as `who`."""
        config = {"prefix": "[x]", "fields": {"who": {"step": str(self.extract.id), "field": "company"}}, **cadence}
        return WatchActionService(account_id=self.account_id).add(
            path_id=self.watch.initial_path_id, action=build_watch_action_input(kind="log", config=config)
        )

    def _feed_item(self, title: str) -> FeedItem:
        return FeedItem.objects.create(
            account_id=self.account_id,
            feed_id=ulid.ulid(),
            source_kind="x",
            external_id=title,
            source_label="x",
            occurred_at=self.now,
            data={"title": title},
        )

    def _extract_ran(self, feed_item: FeedItem, *, state: str = "succeeded", company: str = "") -> None:
        WatchActionRun.objects.create(
            account_id=self.account_id,
            watch_id=self.watch.id,
            action_id=self.extract.id,
            kind="extract",
            feed_item_id=feed_item.id,
            state=state,
            scheduled_at=self.now,
            result={"extracted": {"company": company}, "status": "complete"} if state == "succeeded" else {},
        )

    def _queue(self, step: WatchAction, feed_item: FeedItem) -> None:
        self.run_svc.enqueue(
            watch_id=str(self.watch.id),
            action_id=str(step.id),
            kind=str(step.kind),
            feed_item_id=str(feed_item.id),
            scheduled_at=self.now,
        )

    def _result(self, step: WatchAction, feed_item: FeedItem) -> dict[str, Any]:
        return WatchActionRun.objects.get(action_id=step.id, feed_item_id=feed_item.id).result

    def test_the_drain_hands_the_step_its_inputs_and_records_its_own_missing(self) -> None:
        log = self._log()
        found, not_yet = self._feed_item("a"), self._feed_item("b")
        self._extract_ran(found, company="Acme")
        for feed_item in (found, not_yet):
            self._queue(log, feed_item)
        for run in WatchActionRunService.Global.claim_due(now=self.now):
            WatchDrainOperation(run, now=self.now).run()
        self.assertEqual(self._result(log, found), {"rendered": "[x] who=Acme", "missing": []})
        reason = {"key": "who", "step": str(self.extract.id), "field": "company", "reason": "not_run"}
        self.assertEqual(self._result(log, not_yet)["missing"], [reason])

    def test_a_digest_records_each_runs_own_missing_not_the_batchs(self) -> None:
        log = self._log(delivery="digest", digest_interval_seconds=3600)
        found, not_yet, failed = self._feed_item("a"), self._feed_item("b"), self._feed_item("c")
        self._extract_ran(found, company="Acme")
        self._extract_ran(failed, state="errored")
        for feed_item in (found, not_yet, failed):
            self._queue(log, feed_item)
        window = WatchActionDigestWindow.objects.create(
            account_id=self.account_id, action_id=str(log.id), close_at=self.now - timedelta(seconds=1)
        )
        WatchDigestFlushOperation(window, now=self.now).run()
        rendered = self._result(log, found)["rendered"]
        self.assertIn("who=Acme", rendered)  # the batch's line, the same on every run
        self.assertEqual(self._result(log, found)["missing"], [])
        self.assertEqual([m["reason"] for m in self._result(log, not_yet)["missing"]], ["not_run"])
        self.assertEqual([m["reason"] for m in self._result(log, failed)["missing"]], ["failed"])
        self.assertEqual(self._result(log, failed)["rendered"], rendered)

    def _webhook(self, **cadence: Any) -> WatchAction:
        """A webhook after the extract, sending the extract's `company` as `who`."""
        who = {"step": str(self.extract.id), "field": "company"}
        config = {"url": "https://hooks.example.com/in", "fields": {"who": who}, **cadence}
        return WatchActionService(account_id=self.account_id).add(
            path_id=self.watch.initial_path_id, action=build_watch_action_input(kind="webhook", config=config)
        )

    # A blocked destination ends ERRORED with no result; a result holding only
    # `missing` would fail the webhook's result model (http_status required).
    _BLOCKED = "watches.actions._http_delivery.destination_block_reason"

    def test_a_blocked_send_records_no_missing_its_result_couldnt_read(self) -> None:
        hook = self._webhook()
        feed_item = self._feed_item("a")  # the extract hasn't run: `who` goes without
        self._queue(hook, feed_item)
        with mock.patch(self._BLOCKED, return_value="private address"):
            for run in WatchActionRunService.Global.claim_due(now=self.now):
                WatchDrainOperation(run, now=self.now).run()
        run = WatchActionRun.objects.get(action_id=hook.id, feed_item_id=feed_item.id)
        self.assertEqual((run.state, run.result), ("errored", {}))

    def test_a_blocked_digest_records_no_missing_either(self) -> None:
        hook = self._webhook(delivery="digest", digest_interval_seconds=3600)
        feed_item = self._feed_item("a")
        self._queue(hook, feed_item)
        window = WatchActionDigestWindow.objects.create(
            account_id=self.account_id, action_id=str(hook.id), close_at=self.now - timedelta(seconds=1)
        )
        with mock.patch(self._BLOCKED, return_value="private address"):
            WatchDigestFlushOperation(window, now=self.now).run()
        run = WatchActionRun.objects.get(action_id=hook.id, feed_item_id=feed_item.id)
        self.assertEqual((run.state, run.result), ("errored", {}))
