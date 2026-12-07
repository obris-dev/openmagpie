"""`GET /v1/watches` rows carry their `feed_ids` for a fixed number of queries
a page (the watches, then one grouped WatchFeed read), however many it holds;
and `next_cursor` is null exactly when no more rows exist."""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from openmagpie_schema.watch import WatchListResponse


class WatchListFeedIdsTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="wlist@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.feeds = [self._feed(f"f{n}") for n in range(2)]

    def _feed(self, name: str) -> str:
        response = self.client.post(
            "/v1/feeds",
            {
                "name": name,
                "kind": "curated",
                "poll_interval_seconds": 300,
                "data": {"retention_days": 30},
                "sources": [],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["id"]

    def _watch(self, name: str, feed_ids: list[str]) -> str:
        response = self.client.post(
            "/v1/watches",
            {"name": name, "feed_ids": feed_ids, "actions": [{"kind": "log", "config": {"prefix": "[A]"}}]},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["id"]

    def _list(self) -> WatchListResponse:
        response = self.client.get("/v1/watches")
        self.assertEqual(response.status_code, 200)
        return WatchListResponse.model_validate(response.json())

    def test_each_row_carries_its_own_feeds(self) -> None:
        both = self._watch("both", self.feeds)
        none = self._watch("none", [])
        one = self._watch("one", self.feeds[1:])

        # Sorted: rows written in the same millisecond have ULIDs in no set order.
        rows = {row.id: sorted(row.feed_ids) for row in self._list().items}

        self.assertEqual(rows, {both: sorted(self.feeds), none: [], one: self.feeds[1:]})

    def test_a_page_costs_the_same_queries_for_one_watch_or_twenty(self) -> None:
        # The N+1 check: more watches on the page must not mean more queries.
        self._watch("first", self.feeds)
        with CaptureQueriesContext(connection) as one:
            self._list()
        for n in range(19):
            self._watch(f"more{n}", self.feeds)
        with CaptureQueriesContext(connection) as twenty:
            page = self._list()

        self.assertEqual(len(page.items), 20)
        self.assertEqual(len(twenty.captured_queries), len(one.captured_queries))
        feed_reads = [q["sql"] for q in twenty.captured_queries if 'FROM "watches_watchfeed"' in q["sql"]]
        self.assertEqual(len(feed_reads), 1)


class WatchListPagingTests(TestCase):
    """`next_cursor` is null exactly when no more rows exist (the server reads
    one row past the page, as the feeds list does)."""

    def setUp(self) -> None:
        user = SignupOperation(email="wpage@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        for n in range(2):
            body = {"name": f"W{n}", "feed_ids": [], "actions": [{"kind": "log", "config": {"prefix": "[A]"}}]}
            response = self.client.post("/v1/watches", body, format="json")
            self.assertEqual(response.status_code, 201, response.content)

    def _list(self, query: str) -> WatchListResponse:
        response = self.client.get(f"/v1/watches{query}")
        self.assertEqual(response.status_code, 200, response.content)
        return WatchListResponse.model_validate(response.json())

    def test_next_cursor_is_null_exactly_when_nothing_is_left(self) -> None:
        self.assertIsNone(self._list("?limit=2").next_cursor)  # a full page, and nothing after it
        first = self._list("?limit=1")
        self.assertIsNotNone(first.next_cursor)
        self.assertIsNone(self._list(f"?limit=1&after={first.next_cursor}").next_cursor)
