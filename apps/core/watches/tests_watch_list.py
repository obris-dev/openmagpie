"""`GET /v1/watches` rows: each watch's feeds by name and its action chain as
steps, resolved for the whole page in grouped queries, and a `next_cursor`
that is null exactly when no more rows exist."""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import Feed
from openmagpie_schema.watch import WatchListResponse

FILTER = {"kind": "semantic_filter", "config": {"instructions": "self-hosting tools only", "threshold": 0.8}}
LOG_NOW = {"kind": "log", "config": {"prefix": "[A]"}}
LOG_DIGEST = {"kind": "log", "config": {"prefix": "[D]", "delivery": "digest", "digest_interval_seconds": 3600}}


class WatchListTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="list@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        self.feeds = [self._feed(name) for name in ("Homelab", "Self-hosting", "Rust")]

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

    def _watch(self, name: str, feed_ids: list[str], actions: list[dict]) -> str:
        body = {"name": name, "feed_ids": feed_ids, "actions": actions}
        response = self.client.post("/v1/watches", body, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["id"]

    def _list(self, query: str = "") -> WatchListResponse:
        response = self.client.get(f"/v1/watches{query}")
        self.assertEqual(response.status_code, 200, response.content)
        return WatchListResponse.model_validate(response.json())

    def test_a_row_names_its_feeds_and_lists_its_steps(self) -> None:
        self._watch("Leads", [self.feeds[1], self.feeds[0]], [FILTER, LOG_NOW, LOG_DIGEST])

        row = self._list().items[0]

        self.assertEqual([feed.name for feed in row.feeds], ["Homelab", "Self-hosting"])  # by name
        self.assertEqual(
            [(step.kind, step.delivery) for step in row.steps],
            [("semantic_filter", None), ("log", "instant"), ("log", "digest")],
        )

    def test_a_feed_gone_since_is_left_out(self) -> None:
        self._watch("Leads", [self.feeds[0], self.feeds[1]], [LOG_NOW])
        Feed.objects.filter(id=self.feeds[0]).delete()

        row = self._list().items[0]

        self.assertEqual([feed.name for feed in row.feeds], ["Self-hosting"])
        self.assertEqual(len(row.feed_ids), 2)  # the subscription itself is untouched

    def test_a_pages_queries_dont_grow_with_its_watches(self) -> None:
        def count() -> int:
            with CaptureQueriesContext(connection) as queries:
                self._list()
            return len(queries)

        self._watch("One", [self.feeds[0]], [FILTER, LOG_NOW])
        self._watch("Two", [self.feeds[1]], [LOG_DIGEST])
        few = count()
        for n in range(4):
            self._watch(f"More {n}", [self.feeds[n % 3], self.feeds[2]], [FILTER, LOG_DIGEST])

        self.assertEqual(count(), few)

    def test_next_cursor_is_null_exactly_when_nothing_is_left(self) -> None:
        for n in range(2):
            self._watch(f"W{n}", [self.feeds[0]], [LOG_NOW])

        self.assertIsNone(self._list("?limit=2").next_cursor)  # a full page, and nothing after it
        first = self._list("?limit=1")
        self.assertIsNotNone(first.next_cursor)
        self.assertIsNone(self._list(f"?limit=1&after={first.next_cursor}").next_cursor)
