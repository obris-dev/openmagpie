"""Deleting a feed racing a watch subscribing to it.

The delete checks for watches, then deletes. Without a lock between the two, a
watch saved in that gap keeps a feed that no longer exists. Both sides lock the
feed's row (`FeedService.lock`), so whichever commits first wins cleanly: a
delete that got there first makes the watch's save fail ("no such feed"); a
watch that got there first makes the delete refuse (the feed is in use).

A `TransactionTestCase`, not `TestCase`: one side has to hold its transaction
open on a second connection (a thread) while the other runs, as in
`auth_api/tests_token_family_race.py`.
"""

import threading
import time
from unittest import mock

from django.db import connection
from django.test import TransactionTestCase

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from feeds.models import Feed
from feeds.operations.delete import FeedDeleteOperation, FeedInUseError
from feeds.services import FeedService
from watches.models import WatchFeed
from watches.services import WatchService
from watches.services.watches._service import FeedsGoneError

_WAIT_S = 10


def _in_thread(fn, errors: list[BaseException]) -> threading.Thread:
    def run() -> None:
        try:
            fn()
        except BaseException as exc:  # surfaced by the test, not swallowed
            errors.append(exc)
        finally:
            connection.close()

    thread = threading.Thread(target=run)
    thread.start()
    return thread


def _waiting_on_a_lock() -> bool:
    """True once some other connection in this database waits on a row lock."""
    with connection.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM pg_stat_activity "
            "WHERE datname = current_database() AND pid <> pg_backend_pid() AND wait_event_type = 'Lock'"
        )
        return cur.fetchone()[0] > 0


def _until_blocked() -> bool:
    deadline = time.monotonic() + _WAIT_S
    while not _waiting_on_a_lock():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True


class FeedDeleteRaceTests(TransactionTestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="race@example.com", password="Str0ng-Passw0rd!").run()
        account_id = AccountService.Global.primary_account_id_for(user_id=str(self.user.id))
        assert account_id is not None  # signup always binds a primary account
        self.account_id = account_id
        self.feed = FeedService(account_id=self.account_id).create(
            user_id=str(self.user.id),
            name="Raced",
            kind="curated",
            poll_interval_seconds=300,
            data={"retention_days": 30},
        )
        self.feed_id = str(self.feed.id)

    def _subscribe(self) -> None:
        WatchService(account_id=self.account_id).create(
            user_id=str(self.user.id), name="Late", feed_ids=[self.feed_id], actions=[]
        )

    def test_a_watch_saved_while_the_feed_is_being_deleted_fails_cleanly(self) -> None:
        deleted = threading.Event()
        release = threading.Event()
        original_delete = FeedService.delete

        def delete_then_hold(svc, feed):
            original_delete(svc, feed)
            deleted.set()
            release.wait(_WAIT_S)  # hold the delete's transaction open

        errors: list[BaseException] = []
        with mock.patch.object(FeedService, "delete", delete_then_hold):
            deleting = _in_thread(lambda: FeedDeleteOperation(Feed.objects.get(id=self.feed_id)).run(), errors)
            self.assertTrue(deleted.wait(_WAIT_S), "the delete never reached its delete")
            subscribe_errors: list[BaseException] = []
            subscribing = _in_thread(self._subscribe, subscribe_errors)
            self.assertTrue(_until_blocked(), "the watch's save didn't wait for the delete")
            release.set()
            deleting.join(_WAIT_S)
            subscribing.join(_WAIT_S)

        self.assertEqual(errors, [])
        self.assertEqual([type(exc) for exc in subscribe_errors], [FeedsGoneError])
        self.assertFalse(WatchFeed.objects.filter(feed_id=self.feed_id).exists())

    def test_a_delete_while_a_watch_subscribes_refuses_once_it_has(self) -> None:
        inserted = threading.Event()
        release = threading.Event()
        original_bulk_create = WatchFeed.objects.bulk_create

        def insert_then_hold(rows, *args, **kwargs):
            created = original_bulk_create(rows, *args, **kwargs)
            inserted.set()
            release.wait(_WAIT_S)  # hold the watch's transaction open
            return created

        errors: list[BaseException] = []
        with mock.patch.object(WatchFeed.objects, "bulk_create", insert_then_hold):
            subscribing = _in_thread(self._subscribe, errors)
            self.assertTrue(inserted.wait(_WAIT_S), "the watch never reached its insert")
            delete_errors: list[BaseException] = []
            deleting = _in_thread(lambda: FeedDeleteOperation(Feed.objects.get(id=self.feed_id)).run(), delete_errors)
            self.assertTrue(_until_blocked(), "the delete didn't wait for the watch's save")
            release.set()
            subscribing.join(_WAIT_S)
            deleting.join(_WAIT_S)

        self.assertEqual(errors, [])
        self.assertEqual([type(exc) for exc in delete_errors], [FeedInUseError])
        self.assertTrue(Feed.objects.filter(id=self.feed_id).exists())
