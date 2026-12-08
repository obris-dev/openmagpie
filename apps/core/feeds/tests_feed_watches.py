"""A feed's watches: every answer about the feed carries how many watches
read it, `GET /v1/feeds/<id>/watches` pages them, and a refused delete
counts them and names only the newest few."""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.operations.delete import NAMED_IN_REFUSAL

LOG = {"kind": "log", "config": {"prefix": "[w]"}}


class FeedWatchesTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="feedwatches@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        body = {
            "name": "f",
            "kind": "curated",
            "poll_interval_seconds": 300,
            "data": {"retention_days": 10},
            "sources": [{"spec": {"kind": "rss", "url": "https://a.test/rss", "name": "A"}}],
        }
        resp = self.client.post("/v1/feeds", body, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        self.feed_id = resp.json()["id"]
        self.url = f"/v1/feeds/{self.feed_id}"

    def _watches(self, n: int) -> list[str]:
        ids = []
        for i in range(n):
            resp = self.client.post(
                "/v1/watches", {"name": f"w{i}", "feed_ids": [self.feed_id], "actions": [LOG]}, format="json"
            )
            self.assertEqual(resp.status_code, 201, resp.content)
            ids.append(resp.json()["id"])
        return ids

    def test_every_answer_about_the_feed_counts_its_watches(self) -> None:
        self._watches(2)
        self.assertEqual(self.client.get(self.url).json()["watch_count"], 2)
        self.assertEqual(self.client.get(f"{self.url}?sources=none").json()["watch_count"], 2)
        paused = self.client.patch(f"{self.url}?sources=none", {"is_active": False}, format="json")
        self.assertEqual(paused.json()["watch_count"], 2)
        body = {"name": "f2", "kind": "curated", "poll_interval_seconds": 300, "data": {"retention_days": 10}}
        self.assertEqual(self.client.put(self.url, body, format="json").json()["watch_count"], 2)
        self.assertEqual(self.client.put(f"{self.url}?dry_run=true", body, format="json").json()["watch_count"], 2)

    def test_list_rows_count_their_watches(self) -> None:
        self._watches(3)
        rows = self.client.get("/v1/feeds").json()["items"]
        self.assertEqual([(row["id"], row["watch_count"]) for row in rows], [(self.feed_id, 3)])

    def test_the_feed_list_costs_the_same_queries_for_one_feed_or_many(self) -> None:
        def queries() -> int:
            with CaptureQueriesContext(connection) as ctx:
                self.assertEqual(self.client.get("/v1/feeds").status_code, 200)
            return len(ctx.captured_queries)

        self._watches(1)
        one = queries()
        for i in range(4):
            body = {"name": f"more{i}", "kind": "curated", "poll_interval_seconds": 300, "data": {"retention_days": 10}}
            feed_id = self.client.post("/v1/feeds", body, format="json").json()["id"]
            for j in range(2):
                watch = {"name": f"m{i}{j}", "feed_ids": [feed_id], "actions": [LOG]}
                self.assertEqual(self.client.post("/v1/watches", watch, format="json").status_code, 201)
        self.assertEqual(queries(), one)

    def test_lists_the_watches_newest_first_a_page_at_a_time(self) -> None:
        ids = self._watches(3)
        first = self.client.get(f"{self.url}/watches?limit=2").json()
        self.assertEqual([w["id"] for w in first["items"]], [ids[2], ids[1]])
        self.assertEqual(first["items"][0]["feed_ids"], [self.feed_id])
        rest = self.client.get(f"{self.url}/watches?limit=2&after={first['next_cursor']}").json()
        self.assertEqual([w["id"] for w in rest["items"]], [ids[0]])
        self.assertIsNone(rest["next_cursor"])

    def test_a_feed_with_no_watches_lists_none(self) -> None:
        self.assertEqual(self.client.get(f"{self.url}/watches").json(), {"items": [], "next_cursor": None})
        self.assertEqual(self.client.get(self.url).json()["watch_count"], 0)

    def test_another_accounts_feed_is_not_found(self) -> None:
        other = APIClient()
        other.force_authenticate(user=SignupOperation(email="o@example.com", password="Str0ng-Passw0rd!").run())
        self.assertEqual(other.get(f"{self.url}/watches").status_code, 404)

    def test_a_page_costs_the_same_queries_for_one_watch_or_many(self) -> None:
        def queries() -> int:
            with CaptureQueriesContext(connection) as ctx:
                self.assertEqual(self.client.get(f"{self.url}/watches").status_code, 200)
            return len(ctx.captured_queries)

        self._watches(1)
        one = queries()
        self._watches(4)
        self.assertEqual(queries(), one)

    def test_a_refused_delete_counts_the_watches_and_names_the_first_few(self) -> None:
        self._watches(NAMED_IN_REFUSAL + 2)
        resp = self.client.delete(self.url)
        self.assertEqual(resp.status_code, 409, resp.content)
        body = resp.json()
        self.assertEqual(body["error"], "feed_in_use")
        self.assertEqual(body["watch_count"], NAMED_IN_REFUSAL + 2)
        self.assertEqual(len(body["watches"]), NAMED_IN_REFUSAL)
        self.assertIn("and 2 more", body["detail"])
