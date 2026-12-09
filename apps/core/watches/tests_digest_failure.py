"""A digest flush that fails: each failed flush burns an attempt and the batch
goes terminal at the cap (a down destination drains instead of re-emitting
forever), and an attempt that went out is linked to its runs."""

from datetime import timedelta
from unittest import mock

from django.conf import settings
from django.test import TestCase
from django.utils import timezone

from openmagpie_schema.watch_enums import WatchActionRunState
from watches.actions.log import LogAction
from watches.actions.protocol import OutboundActionResult, OutboundCall
from watches.models import WatchActionDelivery, WatchActionRun
from watches.operations.digest_flush import WatchDigestFlushOperation
from watches.services import WatchDigestWindowService
from watches.tests_digest import _DigestHarness


class DigestFailureTests(_DigestHarness, TestCase):
    def test_persistent_failure_exhausts_and_closes_window(self) -> None:
        # A down destination must not spiral: each failed flush burns one
        # attempt ; after WATCH_RUN_MAX_ATTEMPTS the batch goes terminal FAILED
        # and the window closes, instead of re-emitting a growing batch forever.
        now = timezone.now()
        _, a1, window = self._digest_window_with_items(2, now=now)
        max_attempts = settings.WATCH_RUN_MAX_ATTEMPTS
        later = window.close_at + timedelta(seconds=1)

        with mock.patch.object(LogAction, "run", side_effect=RuntimeError("destination down")):
            for _ in range(max_attempts):
                # Window stays due (open + past close_at) until it goes terminal.
                self.assertEqual(self._count(str(a1.id), "pending"), 2)
                due = list(WatchDigestWindowService.Global.iter_due(now=later))
                self.assertEqual(len(due), 1)
                for w in due:
                    WatchDigestFlushOperation(w, now=later).run()

        # Exhausted: every run terminal FAILED, none left pending, window closed.
        self.assertEqual(self._count(str(a1.id), "failed"), 2)
        self.assertEqual(self._count(str(a1.id), "pending"), 0)
        failed = WatchActionRun.objects.filter(action_id=str(a1.id), state="failed")
        self.assertTrue(all(r.attempts == max_attempts for r in failed))
        window.refresh_from_db()
        self.assertIsNone(window.close_at)
        # And it's no longer due (won't be re-flushed).
        self.assertEqual(list(WatchDigestWindowService.Global.iter_due(now=later)), [])

    def test_a_failed_attempt_is_linked_to_its_runs(self) -> None:
        # A call that went out and failed is the runs' latest attempt: each run
        # points at it (still retrying, and once given up at the cap), so its
        # detail shows where the last try went and what it sent.
        now = timezone.now()
        _, a1, window = self._digest_window_with_items(2, now=now)
        call = OutboundCall(target_host="x.test", method="POST", http_status=503, item_count=2, request_payload={})
        failed = OutboundActionResult(state=WatchActionRunState.FAILED, error="HTTP 503", outbound=call)
        later = window.close_at + timedelta(seconds=1)
        with mock.patch.object(LogAction, "run", return_value=failed):
            self._flush_due(later)
        attempt = WatchActionDelivery.objects.get(action_id=str(a1.id))
        runs = WatchActionRun.objects.filter(action_id=str(a1.id))
        self.assertEqual({r.state for r in runs}, {"pending"})  # still retrying
        self.assertEqual({r.delivery_id for r in runs}, {str(attempt.id)})
        self.assertEqual(
            set(attempt.entry_keys), {str(r.feed_item_id) for r in runs}
        )  # each post's key in what it tried
