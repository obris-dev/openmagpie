"""A backfill of a digest step: its runs join the step's window, so the digest
flush sends them as one batch, as the trigger and the chain advance queue
theirs, instead of the drain sending each item on its own."""

from datetime import timedelta
from unittest import mock

import ulid
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, FeedItem
from watches.actions.log import LogAction
from watches.models import WatchAction, WatchActionBackfill, WatchActionDigestWindow, WatchActionRun
from watches.operations.backfill import WatchBackfillOperation
from watches.operations.digest_flush import WatchDigestFlushOperation
from watches.services import WatchActionRunService, WatchDigestWindowService
from watches.tests_backfill import _two_log_chain


class DigestBackfillTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="digest-backfill@example.com", password="Str0ng-Passw0rd!").run()
        client = APIClient()
        client.force_authenticate(user=user)
        body = _two_log_chain(client)
        self.watch_id = body["id"]
        self.source_id, self.target_id = body["actions"][0]["id"], body["actions"][1]["id"]
        target = WatchAction.objects.get(id=self.target_id)
        self.account_id = str(target.account_id)
        # The backfilled step delivers in an hourly digest.
        WatchAction.objects.filter(id=self.target_id).update(
            config={**target.config, "delivery": "digest", "digest_interval_seconds": 3600}
        )
        self.feed = Feed.objects.create(account_id=self.account_id, user_id=ulid.ulid(), kind="rss", name="F")
        self.now = timezone.now()

    def _passed_source(self) -> None:
        """An item the step before the target passed, for the backfill to pick up."""
        item = FeedItem.objects.create(
            account_id=self.account_id,
            feed_id=self.feed.id,
            source_kind="rss",
            external_id=ulid.ulid(),
            source_label="X",
            data={"title": "t", "url": "https://x.test/a", "kind": "rss"},
            occurred_at=self.now,
        )
        WatchActionRun.objects.create(
            account_id=self.account_id,
            watch_id=self.watch_id,
            action_id=self.source_id,
            kind="log",
            feed_item_id=str(item.id),
            state="succeeded",
            scheduled_at=self.now,
            completed_at=self.now,
        )

    def _backfill(self) -> None:
        job = WatchActionBackfill.objects.create(
            account_id=self.account_id,
            watch_id=self.watch_id,
            target_action_id=self.target_id,
            source_action_id=self.source_id,
            source_is_head=False,
            kind="log",
            replace=False,
            completed_since=self.now - timedelta(days=30),
            state="running",
            scheduled_at=self.now,
            started_at=self.now,
            attempts=1,
        )
        WatchBackfillOperation(job, now=self.now).run()

    def test_a_digest_steps_backfill_goes_out_as_one_batch(self) -> None:
        for _ in range(3):
            self._passed_source()
        self._backfill()

        window = WatchActionDigestWindow.objects.get(account_id=self.account_id, action_id=self.target_id)
        runs = WatchActionRun.objects.filter(action_id=self.target_id)
        self.assertEqual({r.scheduled_at for r in runs}, {window.close_at})  # due at the window's close
        self.assertEqual(list(WatchActionRunService.Global.claim_due(now=window.close_at)), [])  # not the drain's

        later = window.close_at + timedelta(seconds=1)
        with mock.patch.object(LogAction, "run", wraps=LogAction().run) as emit:
            for due in WatchDigestWindowService.Global.iter_due(now=later):
                WatchDigestFlushOperation(due, now=later).run()
        self.assertEqual(emit.call_count, 1)
        self.assertEqual(len(emit.call_args.kwargs["items"]), 3)  # one batch of all three
        self.assertEqual({r.state for r in runs.all()}, {"succeeded"})
