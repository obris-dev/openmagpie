"""Changing a feed's sources a batch at a time: the per-row check, adding a
batch, removing some, and the delete refused while watches use the feed."""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, Source
from openmagpie_schema.feed_sources import (
    SOURCE_BATCH_MAX,
    FeedInUseError,
    SourceAddResult,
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
            _sub("selfhosted"),  # already on the feed
            _rss("https://a.test/feed"),
            _rss("https://a.test/feed"),  # repeats row 2
            _rss("not a url"),
            {"spec": {"kind": "rss"}},  # url missing
            _sub("opensource"),
        ]
        response = self.client.post(f"/v1/feeds/{self.feed_id}/sources?dry_run=true", {"sources": rows}, format="json")

        self.assertEqual(response.status_code, 200, response.content)
        result = SourceAddResult.model_validate(response.json())
        self.assertEqual(
            self._statuses(result.rows),
            [(0, "exists"), (1, "new"), (2, "duplicate"), (3, "invalid"), (4, "invalid"), (5, "new")],
        )
        self.assertEqual(result.rows[2].error, "Same as row 2")
        self.assertIn("url", result.rows[3].error)
        self.assertIn("url", result.rows[4].error)
        self.assertEqual(result.rows[5].display, "r/opensource")
        self.assertEqual((result.added, result.source_count, result.dry_run), (2, 3, True))
        self.assertEqual(Source.objects.filter(feed_id=self.feed_id).count(), 1)  # a preview adds nothing

    def test_a_policy_refusal_lands_on_its_row(self) -> None:
        # Product Hunt needs a server token this test server doesn't have.
        rows = [_sub("python"), {"spec": {"kind": "producthunt_launches"}}]
        with self.settings(PRODUCT_HUNT_TOKEN=""):
            response = self.client.post("/v1/feed-sources/check", {"sources": rows}, format="json")

        checked = SourceCheckResponse.model_validate(response.json())
        self.assertEqual(self._statuses(checked.rows), [(0, "new"), (1, "invalid")])
        self.assertIn("PRODUCT_HUNT_TOKEN", checked.rows[1].error)

    def test_check_without_a_feed_never_says_exists(self) -> None:
        response = self.client.post("/v1/feed-sources/check", {"sources": [_sub("selfhosted")]}, format="json")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self._statuses(SourceCheckResponse.model_validate(response.json()).rows), [(0, "new")])

    def test_add_saves_the_new_rows_and_skips_the_rest(self) -> None:
        rows = [_sub("selfhosted"), _sub("opensource"), _rss("https://a.test/feed")]
        response = self.client.post(f"/v1/feeds/{self.feed_id}/sources", {"sources": rows}, format="json")

        self.assertEqual(response.status_code, 201, response.content)
        result = SourceAddResult.model_validate(response.json())
        self.assertEqual((result.added, result.source_count, result.dry_run), (2, 3, False))
        kinds = sorted(Source.objects.filter(feed_id=self.feed_id).values_list("kind", flat=True))
        self.assertEqual(kinds, ["reddit_subreddit", "reddit_subreddit", "rss"])

    def test_one_invalid_row_refuses_the_whole_batch(self) -> None:
        rows = [_sub("opensource"), _rss("not a url")]
        response = self.client.post(f"/v1/feeds/{self.feed_id}/sources", {"sources": rows}, format="json")

        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(
            self._statuses(SourceCheckResponse.model_validate(response.json()).rows), [(0, "new"), (1, "invalid")]
        )
        self.assertEqual(Source.objects.filter(feed_id=self.feed_id).count(), 1)

    def test_a_batch_has_a_size_limit_and_a_shape(self) -> None:
        url = f"/v1/feeds/{self.feed_id}/sources"
        too_many = [_sub("selfhosted")] * (SOURCE_BATCH_MAX + 1)
        self.assertEqual(self.client.post(url, {"sources": too_many}, format="json").status_code, 400)
        self.assertEqual(self.client.post(url, {"sources": "r/x"}, format="json").status_code, 400)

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
        refusal = FeedInUseError.model_validate(response.json())
        self.assertEqual(refusal.error, "feed_in_use")
        self.assertEqual([(w.id, w.name) for w in refusal.watches], [(first, "Leads"), (second, "Mentions")])
        self.assertIn("Leads, Mentions", refusal.detail)
        self.assertTrue(Feed.objects.filter(id=self.feed_id).exists())
        self.assertTrue(Source.objects.filter(feed_id=self.feed_id).exists())

    def test_an_unused_feed_is_deleted_with_its_sources(self) -> None:
        response = self.client.delete(f"/v1/feeds/{self.feed_id}")

        self.assertEqual(response.status_code, 204, response.content)
        self.assertFalse(Feed.objects.filter(id=self.feed_id).exists())
        self.assertFalse(Source.objects.filter(feed_id=self.feed_id).exists())

    def test_the_guard_is_one_query_however_many_watches(self) -> None:
        self._watch("one")
        with CaptureQueriesContext(connection) as one:
            self.client.delete(f"/v1/feeds/{self.feed_id}")
        for n in range(5):
            self._watch(f"more{n}")
        with CaptureQueriesContext(connection) as six:
            response = self.client.delete(f"/v1/feeds/{self.feed_id}")

        self.assertEqual(len(response.json()["watches"]), 6)
        self.assertEqual(len(six.captured_queries), len(one.captured_queries))
        guard = [q["sql"] for q in six.captured_queries if 'FROM "watches_watch"' in q["sql"]]
        self.assertEqual(len(guard), 1)
