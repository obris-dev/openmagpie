"""A feed's sources a batch at a time: the per-row check, removing some, and
the delete refused while watches use the feed."""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, Source
from feeds.operations.delete import NAMED_IN_REFUSAL
from openmagpie_schema.feed_sources import (
    SOURCE_BATCH_MAX,
    FeedInUseResponse,
    SourceCheckResponse,
    SourceRemoveResult,
)


def _rss(url: str, **extra) -> dict:
    return {"spec": {"kind": "rss", "url": url, **extra}}


def _sub(name: str) -> dict:
    return {"spec": {"kind": "reddit_subreddit", "subreddit": name}}


class SourceBatchTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="batch@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.feed_id = self._feed("f", [_sub("selfhosted")])

    def _feed(self, name: str, sources: list[dict]) -> str:
        body = {"name": name, "poll_interval_seconds": 300, "data": {"retention_days": 30}, "sources": sources}
        response = self.client.post("/v1/feeds", body, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["id"]

    def _statuses(self, rows) -> list[tuple[int, str]]:
        return [(row.index, row.status.value) for row in rows]

    def test_check_gives_every_row_its_own_verdict(self) -> None:
        rows = [
            _rss("https://a.test/feed"),
            _rss("https://a.test/feed"),  # repeats row 1
            _rss("not a url"),
            {"spec": {"kind": "rss"}},  # url missing
            _sub("opensource"),
        ]
        response = self.client.post("/v1/feed-sources/check", {"sources": rows}, format="json")

        self.assertEqual(response.status_code, 200, response.content)
        checked = SourceCheckResponse.model_validate(response.json()).rows
        self.assertEqual(
            self._statuses(checked), [(0, "new"), (1, "duplicate"), (2, "invalid"), (3, "invalid"), (4, "new")]
        )
        self.assertEqual(checked[1].error, "Same as row 1")
        self.assertIn("url", checked[2].error)
        self.assertIn("url", checked[3].error)
        self.assertEqual(checked[4].display, "r/opensource")
        self.assertEqual(Source.objects.filter(feed_id=self.feed_id).count(), 1)  # a check changes nothing

    def test_a_policy_refusal_lands_on_its_row(self) -> None:
        # Product Hunt needs a server token this test server doesn't have.
        rows = [_sub("python"), {"spec": {"kind": "producthunt_launches"}}]
        with self.settings(PRODUCT_HUNT_TOKEN=""):
            response = self.client.post("/v1/feed-sources/check", {"sources": rows}, format="json")

        checked = SourceCheckResponse.model_validate(response.json())
        self.assertEqual(self._statuses(checked.rows), [(0, "new"), (1, "invalid")])
        self.assertIn("PRODUCT_HUNT_TOKEN", checked.rows[1].error)

    def test_a_batch_has_a_size_limit_and_a_shape(self) -> None:
        url = "/v1/feed-sources/check"
        too_many = [_sub("selfhosted")] * (SOURCE_BATCH_MAX + 1)
        self.assertEqual(self.client.post(url, {"sources": too_many}, format="json").status_code, 400)
        self.assertEqual(self.client.post(url, {"sources": "r/x"}, format="json").status_code, 400)

    def test_adding_a_batch_is_not_an_endpoint(self) -> None:
        # Sources are saved with the feed (PUT /v1/feeds/<id>) or as a whole set
        # (PUT .../sources); there is no add-a-batch POST.
        response = self.client.post(f"/v1/feeds/{self.feed_id}/sources", {"sources": [_sub("python")]}, format="json")
        self.assertEqual(response.status_code, 405)

    def test_remove_takes_only_this_feeds_sources(self) -> None:
        other_feed = self._feed("other", [_sub("python")])
        mine = Source.objects.get(feed_id=self.feed_id)
        theirs = Source.objects.get(feed_id=other_feed)

        response = self.client.delete(
            f"/v1/feeds/{self.feed_id}/sources", {"ids": [str(mine.id), str(theirs.id)]}, format="json"
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            SourceRemoveResult.model_validate(response.json()).model_dump(), {"removed": 1, "source_count": 0}
        )
        self.assertTrue(Source.objects.filter(id=theirs.id).exists())

    def test_remove_needs_ids(self) -> None:
        response = self.client.delete(f"/v1/feeds/{self.feed_id}/sources", {"ids": []}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("ids", response.json())

    def test_remove_all_empties_only_this_feed(self) -> None:
        other_feed = self._feed("other", [_sub("python")])

        response = self.client.delete(f"/v1/feeds/{self.feed_id}/sources", {"all": True}, format="json")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            SourceRemoveResult.model_validate(response.json()).model_dump(), {"removed": 1, "source_count": 0}
        )
        self.assertTrue(Source.objects.filter(feed_id=other_feed).exists())

    def test_remove_takes_ids_or_all_never_neither(self) -> None:
        url = f"/v1/feeds/{self.feed_id}/sources"
        # An empty body must not empty the feed; both at once is ambiguous.
        cases = [
            ({}, "send `ids` or `all: true`"),
            ({"all": False}, "send `ids` or `all: true`"),
            ({"all": True, "ids": ["x"]}, "send `ids` or `all: true`, not both"),
        ]
        for body, message in cases:
            with self.subTest(body=body):
                response = self.client.delete(url, body, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.json()["detail"].endswith(message), response.json())
        self.assertEqual(Source.objects.filter(feed_id=self.feed_id).count(), 1)


class FeedDeleteGuardTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="guard@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        body = {"name": "f", "poll_interval_seconds": 300, "data": {"retention_days": 30}, "sources": [_sub("python")]}
        self.feed_id = self.client.post("/v1/feeds", body, format="json").json()["id"]

    def _watch(self, name: str) -> str:
        body = {"name": name, "feed_ids": [self.feed_id], "actions": [{"kind": "log", "config": {"prefix": "[A]"}}]}
        response = self.client.post("/v1/watches", body, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["id"]

    def test_a_feed_a_watch_uses_is_not_deleted(self) -> None:
        first = self._watch("Leads")
        second = self._watch("Mentions")

        response = self.client.delete(f"/v1/feeds/{self.feed_id}")

        self.assertEqual(response.status_code, 409, response.content)
        refusal = FeedInUseResponse.model_validate(response.json())
        self.assertEqual(refusal.error, "feed_in_use")
        self.assertEqual(refusal.watch_count, 2)
        self.assertEqual([(w.id, w.name) for w in refusal.watches], [(second, "Mentions"), (first, "Leads")])
        self.assertIn("Mentions, Leads", refusal.detail)
        self.assertTrue(Feed.objects.filter(id=self.feed_id).exists())
        self.assertTrue(Source.objects.filter(feed_id=self.feed_id).exists())

    def test_an_unused_feed_is_deleted_with_its_sources(self) -> None:
        response = self.client.delete(f"/v1/feeds/{self.feed_id}")

        self.assertEqual(response.status_code, 204, response.content)
        self.assertFalse(Feed.objects.filter(id=self.feed_id).exists())
        self.assertFalse(Source.objects.filter(feed_id=self.feed_id).exists())

    def _guard_queries(self) -> tuple[dict, list[str]]:
        """Delete the feed (refused); the refusal and the guard's reads of
        watches: the page of names and any COUNT."""
        with CaptureQueriesContext(connection) as ctx:
            response = self.client.delete(f"/v1/feeds/{self.feed_id}")
        self.assertEqual(response.status_code, 409, response.content)
        reads = [q["sql"] for q in ctx.captured_queries if '"watches_watch' in q["sql"]]
        return response.json(), reads

    def test_a_refusal_short_of_a_full_page_is_one_query(self) -> None:
        for n in range(NAMED_IN_REFUSAL - 1):
            self._watch(f"w{n}")
        refusal, reads = self._guard_queries()
        self.assertEqual(refusal["watch_count"], NAMED_IN_REFUSAL - 1)
        self.assertEqual(len(reads), 1, reads)
        self.assertNotIn("COUNT(", reads[0])

    def test_a_full_page_counts_the_rest_once(self) -> None:
        for n in range(NAMED_IN_REFUSAL + 1):
            self._watch(f"w{n}")
        refusal, reads = self._guard_queries()
        self.assertEqual(refusal["watch_count"], NAMED_IN_REFUSAL + 1)
        self.assertEqual(len(refusal["watches"]), NAMED_IN_REFUSAL)
        self.assertEqual(len(reads), 2, reads)
        self.assertEqual(sum("COUNT(" in sql for sql in reads), 1, reads)
