"""Every answer about a watch (GET, PATCH, POST and PUT, real or preview)
lists the feeds it reads (name, status, source count) in `feed_ids` order,
in a fixed number of queries."""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from feeds.models import Feed
from watches.services import WatchService

LOG = {"kind": "log", "config": {"prefix": "[d]"}}


class WatchDetailFeedsTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="detail@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _feed(self, name: str, *, sources: int, is_active: bool = True) -> str:
        body = {
            "name": name,
            "kind": "curated",
            "poll_interval_seconds": 300,
            "data": {"retention_days": 10},
            "is_active": is_active,
            "sources": [
                {"spec": {"kind": "rss", "url": f"https://{name}-{i}.test/rss", "name": f"S{i}"}}
                for i in range(sources)
            ],
        }
        resp = self.client.post("/v1/feeds", body, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()["id"]

    def _watch(self, feed_ids: list[str]) -> str:
        resp = self.client.post("/v1/watches", {"name": "w", "feed_ids": feed_ids, "actions": [LOG]}, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()["id"]

    def test_lists_each_feed_in_feed_ids_order(self) -> None:
        b = self._feed("bravo", sources=2)
        a = self._feed("alpha", sources=0, is_active=False)
        watch_id = self._watch([b, a])

        resp = self.client.get(f"/v1/watches/{watch_id}")
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        self.assertEqual([f["id"] for f in body["feeds"]], body["feed_ids"])
        by_id = {f["id"]: f for f in body["feeds"]}
        self.assertEqual(by_id[b], {"id": b, "name": "bravo", "is_active": True, "source_count": 2})
        self.assertEqual(by_id[a], {"id": a, "name": "alpha", "is_active": False, "source_count": 0})

    def test_feeds_follow_the_ids_given_not_the_feeds_own_order(self) -> None:
        # Created alpha first, so the feeds' own (id) order is alpha, bravo;
        # asked for bravo, alpha, the answer must keep that order.
        a = self._feed("alpha", sources=0)
        b = self._feed("bravo", sources=1)
        account_id = AccountService.Global.primary_account_id_for(user_id=str(self.user.id))
        assert account_id is not None  # signup always binds a primary account
        rows = WatchService(account_id=account_id).feeds_with_source_counts([b, a])
        self.assertEqual([(str(feed.id), count) for feed, count in rows], [(b, 1), (a, 0)])

    def test_a_feed_that_is_gone_is_left_out(self) -> None:
        # The API refuses to delete a feed in use, so remove the row directly:
        # a subscription left from before that guard.
        keep, gone = self._feed("keep", sources=1), self._feed("gone", sources=1)
        watch_id = self._watch([keep, gone])
        Feed.objects.filter(id=gone).delete()

        body = self.client.get(f"/v1/watches/{watch_id}").json()
        self.assertIn(gone, body["feed_ids"])
        self.assertEqual([f["id"] for f in body["feeds"]], [keep])

    def test_create_and_save_answer_with_the_feeds_too(self) -> None:
        feed = self._feed("alpha", sources=2)
        expected = [{"id": feed, "name": "alpha", "is_active": True, "source_count": 2}]
        body = {"name": "w", "feed_ids": [feed], "actions": [LOG]}

        preview = self.client.post("/v1/watches?dry_run=true", body, format="json")
        self.assertEqual(preview.json()["feeds"], expected)
        created = self.client.post("/v1/watches", body, format="json")
        self.assertEqual(created.status_code, 201, created.content)
        self.assertEqual(created.json()["feeds"], expected)

        url = f"/v1/watches/{created.json()['id']}"
        saved = self.client.put(url, {**body, "name": "w2"}, format="json")
        self.assertEqual(saved.status_code, 200, saved.content)
        self.assertEqual(saved.json()["feeds"], expected)
        self.assertEqual(self.client.put(f"{url}?dry_run=true", body, format="json").json()["feeds"], expected)

    def test_pause_answers_with_the_feeds_too(self) -> None:
        feed = self._feed("alpha", sources=1)
        watch_id = self._watch([feed])
        resp = self.client.patch(f"/v1/watches/{watch_id}", {"is_active": False}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual([f["id"] for f in resp.json()["feeds"]], [feed])

    def test_query_count_does_not_grow_with_feeds(self) -> None:
        def queries(watch_id: str) -> int:
            with CaptureQueriesContext(connection) as ctx:
                self.assertEqual(self.client.get(f"/v1/watches/{watch_id}").status_code, 200)
            return len(ctx.captured_queries)

        one = self._watch([self._feed("one", sources=1)])
        many = self._watch([self._feed(f"f{i}", sources=2) for i in range(5)])
        self.assertEqual(queries(one), queries(many))
