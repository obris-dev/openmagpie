"""Turning a watch on starts from now: a new subscription (create, or a feed
added in an edit) and a resume put each cursor at its feed's newest item, so
the trigger pass skips what was collected before. A feed with no items keeps a
blank cursor and reads everything it gets."""

import ulid
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, FeedItem
from openmagpie_schema.watch import WATCH_MAX_FEEDS, build_watch_action_input
from watches.models import Watch, WatchActionRun, WatchFeed
from watches.operations.trigger import WatchTriggerOperation
from watches.services import WatchService
from watches.services.watches._service import TooManyFeedsError

LOG = build_watch_action_input(kind="log", config={"prefix": "[c]"})


class WatchCursorTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="cursor@example.com", password="Str0ng-Passw0rd!").run()
        account_id = AccountService.Global.primary_account_id_for(user_id=str(self.user.id))
        assert account_id is not None  # signup always binds a primary account
        self.account_id = account_id
        self.svc = WatchService(account_id=account_id)
        self.n = 0

    def _feed(self) -> Feed:
        return Feed.objects.create(account_id=self.account_id, user_id=str(self.user.id), kind="x", name="f")

    def _items(self, feed: Feed, count: int) -> None:
        for _ in range(count):
            self.n += 1
            FeedItem.objects.create(
                account_id=self.account_id,
                feed_id=str(feed.id),
                source_kind="x",
                external_id=f"e{self.n}",
                source_label="x",
                occurred_at=timezone.now(),
                data={"title": f"t{self.n}"},
            )

    def _watch(self, *feeds: Feed):
        return self.svc.create(user_id=str(self.user.id), name="w", feed_ids=[str(f.id) for f in feeds], actions=[LOG])

    def _runs_after_trigger(self, watch) -> int:
        WatchTriggerOperation(watch).run()
        return WatchActionRun.objects.filter(watch_id=watch.id).count()

    def test_a_new_watch_skips_items_collected_before_it(self) -> None:
        feed = self._feed()
        self._items(feed, 3)
        watch = self._watch(feed)
        self.assertEqual(self._runs_after_trigger(watch), 0)

        self._items(feed, 2)
        self.assertEqual(self._runs_after_trigger(watch), 2)

    def test_a_watch_on_an_empty_feed_reads_everything_it_gets(self) -> None:
        feed = self._feed()
        watch = self._watch(feed)
        self.assertEqual(WatchFeed.objects.get(watch_id=watch.id).last_item_id, "")

        self._items(feed, 2)
        self.assertEqual(self._runs_after_trigger(watch), 2)

    def test_a_resume_skips_what_arrived_while_paused(self) -> None:
        feed = self._feed()
        watch = self._watch(feed)
        self.svc.set_active(watch, is_active=False)
        self._items(feed, 4)

        self.svc.set_active(watch, is_active=True)
        self.assertEqual(self._runs_after_trigger(watch), 0)
        self._items(feed, 1)
        self.assertEqual(self._runs_after_trigger(watch), 1)

    def test_a_stale_trigger_advance_leaves_a_resumes_place(self) -> None:
        # The trigger pass read the cursor, then a resume moved it to head
        # before the pass wrote its advance: the advance must not pull it back.
        feed = self._feed()
        watch = self._watch(feed)
        self._items(feed, 1)
        read_by_pass = WatchFeed.objects.get(watch_id=watch.id)
        pass_upper = FeedItem.objects.filter(feed_id=feed.id).order_by("-id").values_list("id", flat=True)[0]

        self.svc.set_active(watch, is_active=False)
        self._items(feed, 2)
        self.svc.set_active(watch, is_active=True)
        head = WatchFeed.objects.get(watch_id=watch.id).last_item_id

        self.assertEqual(self.svc.advance_watermark(read_by_pass, last_item_id=pass_upper), 0)
        self.assertEqual(WatchFeed.objects.get(watch_id=watch.id).last_item_id, head)

    def test_of_two_racing_resumes_only_the_first_moves_the_cursors(self) -> None:
        # Both requests read the watch paused; the second lands after more
        # items arrived. It must not skip them: the first resume owns the move.
        feed = self._feed()
        watch = self._watch(feed)
        self.svc.set_active(watch, is_active=False)
        first, second = self.svc.get(str(watch.id)), self.svc.get(str(watch.id))
        self._items(feed, 2)
        self.svc.set_active(first, is_active=True)
        self._items(feed, 3)

        self.svc.set_active(second, is_active=True)
        self.assertTrue(self.svc.get(str(watch.id)).is_active)
        self.assertEqual(self._runs_after_trigger(self.svc.get(str(watch.id))), 3)

    def test_an_active_watch_set_active_again_keeps_its_place(self) -> None:
        feed = self._feed()
        watch = self._watch(feed)
        self._items(feed, 2)

        self.svc.set_active(watch, is_active=True)
        self.assertEqual(self._runs_after_trigger(watch), 2)

    def test_an_edit_turning_the_watch_on_is_a_resume(self) -> None:
        feed = self._feed()
        watch = self._watch(feed)
        self.svc.set_active(watch, is_active=False)
        self._items(feed, 3)

        self.svc.update(watch, name="w", is_active=True, feed_ids=[str(feed.id)], actions=[LOG])
        self.assertEqual(self._runs_after_trigger(watch), 0)

    def test_an_edit_keeps_a_kept_feeds_place_and_starts_an_added_one_now(self) -> None:
        kept, added = self._feed(), self._feed()
        watch = self._watch(kept)
        self._items(kept, 2)
        self._items(added, 5)

        self.svc.update(watch, name="w", is_active=True, feed_ids=[str(kept.id), str(added.id)], actions=[LOG])
        self.assertEqual(self._runs_after_trigger(watch), 2)

    def test_a_resume_costs_the_same_for_one_feed_or_many(self) -> None:
        def resume_queries(feed_count: int) -> int:
            feeds = [self._feed() for _ in range(feed_count)]
            for feed in feeds:
                self._items(feed, 2)
            watch = self._watch(*feeds)
            self.svc.set_active(watch, is_active=False)
            with CaptureQueriesContext(connection) as ctx:
                self.svc.set_active(watch, is_active=True)
            return len(ctx.captured_queries)

        self.assertEqual(resume_queries(1), resume_queries(4))

    def _watch_row_writes(self, run) -> int:
        table = Watch._meta.db_table
        with CaptureQueriesContext(connection) as ctx:
            run()
        return sum(1 for q in ctx.captured_queries if q["sql"].startswith(f'UPDATE "{table}"'))

    def test_a_resume_and_an_edit_each_write_the_watch_row_once(self) -> None:
        feed = self._feed()
        watch = self._watch(feed)
        self.svc.set_active(watch, is_active=False)
        self.assertEqual(self._watch_row_writes(lambda: self.svc.set_active(watch, is_active=True)), 1)

        self.svc.set_active(watch, is_active=False)

        def edit() -> None:
            self.svc.update(watch, name="w2", is_active=True, feed_ids=[str(feed.id)], actions=[LOG])

        self.assertEqual(self._watch_row_writes(edit), 1)

    def test_resume_over_http(self) -> None:
        client = APIClient()
        client.force_authenticate(user=self.user)
        feed = self._feed()
        watch = self._watch(feed)
        self.assertEqual(client.patch(f"/v1/watches/{watch.id}", {"is_active": False}, format="json").status_code, 200)
        self._items(feed, 3)

        resp = client.patch(f"/v1/watches/{watch.id}", {"is_active": True}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(self._runs_after_trigger(self.svc.get(str(watch.id))), 0)

    def test_another_accounts_feed_reads_as_empty(self) -> None:
        # The other feed HAS an item, so only the account scope keeps it out.
        other_account = ulid.ulid()
        other = Feed.objects.create(account_id=other_account, user_id=ulid.ulid(), kind="x", name="o")
        FeedItem.objects.create(
            account_id=other_account,
            feed_id=str(other.id),
            source_kind="x",
            external_id="o1",
            source_label="x",
            occurred_at=timezone.now(),
            data={"title": "o"},
        )
        self.assertEqual(
            self.svc._at_head([WatchFeed(account_id=self.account_id, feed_id=str(other.id))])[0].last_item_id, ""
        )


class WatchFeedCapTests(TestCase):
    """A watch subscribes to at most WATCH_MAX_FEEDS feeds, which bounds every
    step that walks them (the save, the trigger pass, a resume)."""

    def setUp(self) -> None:
        self.user = SignupOperation(email="cap@example.com", password="Str0ng-Passw0rd!").run()
        account_id = AccountService.Global.primary_account_id_for(user_id=str(self.user.id))
        assert account_id is not None  # signup always binds a primary account
        self.account_id = account_id
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.feed_ids = [
            str(Feed.objects.create(account_id=account_id, user_id=str(self.user.id), kind="curated", name=f"f{i}").id)
            for i in range(WATCH_MAX_FEEDS + 1)
        ]

    def _create(self, feed_ids: list[str]):
        body = {"name": "w", "feed_ids": feed_ids, "actions": [{"kind": "log", "config": {"prefix": "[c]"}}]}
        return self.client.post("/v1/watches", body, format="json")

    def test_the_service_refuses_past_the_cap_too(self) -> None:
        # A caller that skips the serializer still can't exceed it, and
        # nothing is written.
        svc = WatchService(account_id=self.account_id)
        with self.assertRaises(TooManyFeedsError):
            svc.create(user_id=str(self.user.id), name="w", feed_ids=self.feed_ids, actions=[LOG])
        self.assertFalse(Watch.objects.filter(account_id=self.account_id).exists())

        watch = svc.create(user_id=str(self.user.id), name="w", feed_ids=self.feed_ids[:1], actions=[LOG])
        with self.assertRaises(TooManyFeedsError):
            svc.update(watch, name="w", is_active=True, feed_ids=self.feed_ids, actions=[LOG])
        self.assertEqual(WatchFeed.objects.filter(watch_id=watch.id).count(), 1)

    def test_the_cap_saves(self) -> None:
        resp = self._create(self.feed_ids[:WATCH_MAX_FEEDS])
        self.assertEqual(resp.status_code, 201, resp.content)

    def test_one_past_the_cap_is_refused_on_feed_ids(self) -> None:
        resp = self._create(self.feed_ids)
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("feed_ids", resp.json())
