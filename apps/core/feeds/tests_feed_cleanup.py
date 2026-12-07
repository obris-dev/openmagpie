"""Deleting a feed removes it and its sources at once and queues its items
(`FeedCleanup`); `clean_deleted_feeds` then deletes them in batches."""

from datetime import timedelta
from io import StringIO
from unittest import mock

from django.conf import settings
from django.core.management import call_command
from django.db import DatabaseError, connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from common.locks import poll_lock
from feeds.models import Feed, FeedCleanup, FeedItem, Source
from feeds.operations.delete import FeedDeleteOperation
from feeds.services import FeedItemService, FeedService

ITEMS = FeedItem._meta.db_table


class FeedCleanupTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="cleanup@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        self.feed_id = self._feed("Deleted")
        self.kept_id = self._feed("Kept")
        self.account_id = Feed.objects.get(id=self.feed_id).account_id

    def _feed(self, name: str) -> str:
        body = {
            "name": name,
            "poll_interval_seconds": 300,
            "data": {"retention_days": 30},
            "sources": [{"spec": {"kind": "reddit_subreddit", "subreddit": "selfhosted"}}],
        }
        response = self.client.post("/v1/feeds", body, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["id"]

    def _items(self, feed_id: str, count: int) -> None:
        FeedItem.objects.bulk_create(
            FeedItem(
                account_id=self.account_id,
                feed_id=feed_id,
                source_kind="reddit_subreddit",
                external_id=f"{feed_id}-{n}",
                occurred_at=timezone.now(),
                data={},
            )
            for n in range(count)
        )

    def _settle(self) -> None:
        """Age the queue rows past a poll lease, so no poll can still write."""
        old = timezone.now() - timedelta(seconds=settings.POLL_LOCK_TIMEOUT_SECONDS + 1)
        FeedCleanup.objects.update(created_at=old)

    def _delete(self) -> list[str]:
        """Delete the feed over HTTP; the SQL it ran."""
        with CaptureQueriesContext(connection) as queries:
            response = self.client.delete(f"/v1/feeds/{self.feed_id}")
        self.assertEqual(response.status_code, 204, response.content)
        return [query["sql"] for query in queries.captured_queries]

    def test_delete_removes_the_feed_and_sources_now_and_queues_the_items(self) -> None:
        self._items(self.feed_id, 3)

        self._delete()

        self.assertFalse(Feed.objects.filter(id=self.feed_id).exists())
        self.assertFalse(Source.objects.filter(feed_id=self.feed_id).exists())
        self.assertEqual(FeedItem.objects.filter(feed_id=self.feed_id).count(), 3)
        self.assertTrue(FeedCleanup.objects.filter(feed_id=self.feed_id).exists())

    def test_the_delete_never_touches_the_item_log(self) -> None:
        # However large the log, the request (and the locks it holds) costs
        # the same: the items are the job's.
        self._items(self.feed_id, 50)

        statements = self._delete()

        self.assertFalse([sql for sql in statements if FeedItem._meta.db_table in sql])

    def test_the_job_deletes_the_items_in_batches_and_only_that_feeds(self) -> None:
        self._items(self.feed_id, 5)
        self._items(self.kept_id, 2)
        self._delete()
        self._settle()

        with CaptureQueriesContext(connection) as queries:
            done = FeedService.Global.clean_deleted_feeds(batch=2)

        self.assertEqual((done.items_deleted, done.feeds_finished, done.feeds_waiting), (5, 1, 0))
        deletes = [q["sql"] for q in queries.captured_queries if q["sql"].startswith(f'DELETE FROM "{ITEMS}"')]
        self.assertEqual(len(deletes), 3)  # 5 items, 2 per statement
        self.assertFalse(FeedItem.objects.filter(feed_id=self.feed_id).exists())
        self.assertEqual(FeedItem.objects.filter(feed_id=self.kept_id).count(), 2)
        self.assertFalse(FeedCleanup.objects.exists())

    def test_a_pass_out_of_time_leaves_the_rest_for_the_next(self) -> None:
        self._items(self.feed_id, 3)
        self._delete()

        stopped = FeedService.Global.clean_deleted_feeds(batch=1, budget_seconds=-1)
        self.assertEqual((stopped.items_deleted, stopped.feeds_waiting), (0, 1))

        self._settle()
        finished = FeedService.Global.clean_deleted_feeds(batch=1)
        self.assertEqual((finished.items_deleted, finished.feeds_waiting), (3, 0))

    def test_the_command_drains_the_queue_and_a_rerun_does_nothing(self) -> None:
        self._items(self.feed_id, 3)
        self._delete()
        self._settle()

        call_command("clean_deleted_feeds", stdout=StringIO())
        self.assertFalse(FeedItem.objects.filter(feed_id=self.feed_id).exists())
        self.assertFalse(FeedCleanup.objects.exists())

        again = FeedService.Global.clean_deleted_feeds()
        self.assertEqual((again.items_deleted, again.feeds_finished), (0, 0))

    def test_items_a_poll_writes_after_the_delete_are_cleaned_too(self) -> None:
        # A poll already running when the feed was deleted keeps recording.
        self._items(self.feed_id, 2)
        self._delete()

        first = FeedService.Global.clean_deleted_feeds()
        self.assertEqual((first.items_deleted, first.feeds_finished), (2, 0))  # queue row kept: too new
        self._items(self.feed_id, 3)  # the late poll's items
        self._settle()
        second = FeedService.Global.clean_deleted_feeds()

        self.assertEqual((second.items_deleted, second.feeds_finished, second.feeds_waiting), (3, 1, 0))
        self.assertFalse(FeedItem.objects.filter(feed_id=self.feed_id).exists())

    def test_a_feed_isnt_finished_while_a_poll_holds_it(self) -> None:
        self._delete()
        self._settle()

        with poll_lock(self.feed_id) as held:
            self.assertTrue(held)
            during = FeedService.Global.clean_deleted_feeds()
        after = FeedService.Global.clean_deleted_feeds()

        self.assertEqual((during.feeds_finished, during.feeds_waiting), (0, 1))
        self.assertEqual((after.feeds_finished, after.feeds_waiting), (1, 0))

    def test_a_second_delete_of_the_same_feed_is_a_no_op(self) -> None:
        # A double-click or a retry: both requests loaded the feed before
        # either deleted it.
        feed = Feed.objects.get(id=self.feed_id)
        stale = Feed.objects.get(id=self.feed_id)

        FeedDeleteOperation(feed).run()
        FeedDeleteOperation(stale).run()

        self.assertEqual(FeedCleanup.objects.filter(feed_id=self.feed_id).count(), 1)

    def _clock(self, *, batches: int):
        """A clock with time for `batches` batches in a pass, then out of it."""
        ticks = [0.0] * (batches + 1) + [10_000.0] * 50
        return mock.patch("feeds.services.feeds._global.time.monotonic", side_effect=ticks)

    def test_a_pass_stopped_mid_feed_resumes_where_it_left_off(self) -> None:
        self._items(self.feed_id, 5)
        self._delete()
        self._settle()

        with self._clock(batches=1):
            stopped = FeedService.Global.clean_deleted_feeds(batch=2)
        self.assertEqual((stopped.items_deleted, stopped.feeds_waiting), (2, 1))
        self.assertEqual(FeedItem.objects.filter(feed_id=self.feed_id).count(), 3)

        finished = FeedService.Global.clean_deleted_feeds(batch=2)
        self.assertEqual((finished.items_deleted, finished.feeds_finished), (3, 1))

    def test_a_feed_with_no_items_finishes_on_its_first_eligible_pass(self) -> None:
        self._delete()
        self._settle()

        done = FeedService.Global.clean_deleted_feeds()

        self.assertEqual((done.items_deleted, done.feeds_finished, done.feeds_waiting), (0, 1, 0))

    def test_feeds_take_turns_so_a_big_one_doesnt_hold_up_the_rest(self) -> None:
        self._items(self.feed_id, 6)  # deleted first, so first in line
        self._delete()
        self._items(self.kept_id, 2)
        self.feed_id = self.kept_id
        self._delete()

        with self._clock(batches=2):
            FeedService.Global.clean_deleted_feeds(batch=2)

        # One batch each, not two from the first feed.
        self.assertEqual(FeedItem.objects.filter(feed_id=self.kept_id).count(), 0)
        self.assertEqual(FeedItem.objects.exclude(feed_id=self.kept_id).count(), 4)

    def test_a_feed_that_fails_doesnt_block_the_others(self) -> None:
        stuck_id = self.feed_id
        self._items(stuck_id, 2)
        self._delete()
        self._items(self.kept_id, 2)
        self.feed_id = self.kept_id
        self._delete()
        self._settle()
        real = FeedItemService.Global.delete_batch

        def fail_one(*, account_id, feed_id, limit):
            if feed_id == stuck_id:
                raise DatabaseError("statement timeout")
            return real(account_id=account_id, feed_id=feed_id, limit=limit)

        with (
            mock.patch.object(FeedItemService.Global, "delete_batch", side_effect=fail_one),
            self.assertLogs("feeds", "ERROR"),
        ):
            done = FeedService.Global.clean_deleted_feeds()

        self.assertEqual((done.items_deleted, done.feeds_finished, done.feeds_waiting), (2, 1, 1))
        self.assertTrue(FeedCleanup.objects.filter(feed_id=stuck_id).exists())
