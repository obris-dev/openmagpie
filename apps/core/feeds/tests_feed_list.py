"""`GET /v1/feeds` rows carry `source_count`: two queries a page (the feeds,
then one grouped count), however many feeds it holds."""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, Source
from feeds.services.sources import SourceService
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

    def test_a_page_that_ends_the_list_has_no_cursor(self) -> None:
        self._create("one", 0)
        self._create("two", 0)

        page = FeedListResponse.model_validate(self.client.get("/v1/feeds", {"limit": 2}).json())

        self.assertEqual(len(page.items), 2)
        self.assertIsNone(page.next_cursor)

    def test_another_accounts_sources_are_not_counted(self) -> None:
        mine = self._create("mine", 2)
        other = SignupOperation(email="other@example.com", password="Str0ng-Passw0rd!").run()
        theirs = APIClient()
        theirs.force_authenticate(user=other)
        theirs.post("/v1/feeds", _feed("theirs", ["https://mine-0.test/rss"]), format="json")

        self.assertEqual([(row.id, row.source_count) for row in self._list().items], [(mine, 2)])

    def test_counts_read_only_this_accounts_sources(self) -> None:
        # Direct at the service: another account's sources under the SAME feed
        # id must not count, so another account's feed counts nothing.
        mine = Feed.objects.get(id=self._create("mine", 2))
        Source.objects.create(account_id="0" * 26, feed_id=mine.id, kind="rss", spec={}, spec_hash="x")

        self.assertEqual(SourceService(account_id=str(mine.account_id)).counts([str(mine.id)]), {str(mine.id): 2})
        self.assertEqual(SourceService(account_id="0" * 26).counts([str(mine.id)]), {str(mine.id): 1})
        self.assertEqual(SourceService(account_id="1" * 26).counts([str(mine.id)]), {})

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
        source_reads = [q["sql"] for q in twenty.captured_queries if 'FROM "feeds_source"' in q["sql"]]
        self.assertEqual(len(source_reads), 1)


class FeedListSearchTests(TestCase):
    """`?q=` narrows the list to names containing it, any case, for a picker's
    search box; the paging is the same."""

    def setUp(self) -> None:
        self.user = SignupOperation(email="search@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        for name in ("Show HN", "Ask HN", "Data eng subreddits"):
            self.assertEqual(self.client.post("/v1/feeds", _feed(name, []), format="json").status_code, 201)

    def _names(self, query: str) -> list[str]:
        response = self.client.get(f"/v1/feeds?{query}")
        self.assertEqual(response.status_code, 200, response.content)
        return [row.name for row in FeedListResponse.model_validate(response.json()).items]

    def test_names_containing_the_text_any_case(self) -> None:
        self.assertEqual(self._names("q=hn"), ["Ask HN", "Show HN"])
        self.assertEqual(self._names("q=SUBREDDIT"), ["Data eng subreddits"])
        self.assertEqual(self._names("q=nothing"), [])
        self.assertEqual(len(self._names("q=")), 3)

    def test_a_search_with_a_nul_is_refused(self) -> None:
        # Postgres can't query with one: a 400 under q, not a 500.
        refused = self.client.get("/v1/feeds", {"q": "a\x00b"})
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertEqual(refused.json(), {"q": ["Null characters are not allowed."]})

    def test_a_search_longer_than_any_name_is_refused(self) -> None:
        self.assertEqual(self.client.get(f"/v1/feeds?q={'h' * 255}").status_code, 200)
        refused = self.client.get(f"/v1/feeds?q={'h' * 256}")
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertIn("q", refused.json())

    def test_pages_within_the_search(self) -> None:
        first = self.client.get("/v1/feeds?q=hn&limit=1").json()
        self.assertEqual([row["name"] for row in first["items"]], ["Ask HN"])
        rest = self.client.get(f"/v1/feeds?q=hn&limit=1&after={first['next_cursor']}").json()
        self.assertEqual(([row["name"] for row in rest["items"]], rest["next_cursor"]), (["Show HN"], None))
