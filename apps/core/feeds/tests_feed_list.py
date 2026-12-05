"""`GET /v1/feeds` rows carry `source_count`, counted in the page's one query."""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from openmagpie_schema.feed import FeedListResponse


def _feed(name: str, urls: list[str]) -> dict:
    return {
        "name": name,
        "kind": "curated",
        "poll_interval_seconds": 300,
        "data": {"retention_days": 30},
        "sources": [{"spec": {"kind": "rss", "url": url, "name": url}} for url in urls],
    }


class FeedListSourceCountTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="list@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _create(self, name: str, source_count: int) -> str:
        urls = [f"https://{name}-{n}.test/rss" for n in range(source_count)]
        response = self.client.post("/v1/feeds", _feed(name, urls), format="json")
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["id"]

    def _list(self) -> FeedListResponse:
        response = self.client.get("/v1/feeds")
        self.assertEqual(response.status_code, 200)
        return FeedListResponse.model_validate(response.json())

    def test_each_row_counts_its_own_sources(self) -> None:
        none = self._create("empty", 0)
        three = self._create("three", 3)

        counts = {row.id: row.source_count for row in self._list().items}

        self.assertEqual(counts, {none: 0, three: 3})

    def test_another_accounts_sources_are_not_counted(self) -> None:
        mine = self._create("mine", 2)
        other = SignupOperation(email="other@example.com", password="Str0ng-Passw0rd!").run()
        theirs = APIClient()
        theirs.force_authenticate(user=other)
        theirs.post("/v1/feeds", _feed("theirs", ["https://mine-0.test/rss"]), format="json")

        self.assertEqual([(row.id, row.source_count) for row in self._list().items], [(mine, 2)])

    def test_a_page_costs_the_same_queries_for_one_feed_or_twenty(self) -> None:
        # The N+1 check: the count rides the list query, so more feeds on
        # the page must not mean more queries.
        self._create("first", 2)
        with CaptureQueriesContext(connection) as one:
            self._list()
        for n in range(19):
            self._create(f"more{n}", 2)
        with CaptureQueriesContext(connection) as twenty:
            page = self._list()

        self.assertEqual(len(page.items), 20)
        self.assertEqual(len(twenty.captured_queries), len(one.captured_queries))
        feed_selects = [q["sql"] for q in twenty.captured_queries if 'FROM "feeds_feed"' in q["sql"]]
        self.assertEqual(len(feed_selects), 1)
        self.assertIn('FROM "feeds_source"', feed_selects[0])
