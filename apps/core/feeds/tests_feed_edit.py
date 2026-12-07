"""Editing a feed in one request (settings and sources together, all or
nothing), resyncing selected sources in one request, and the one readiness
rule feed writes share with `/v1/source-kinds`."""

from contextlib import contextmanager
from datetime import timedelta
from unittest import mock

from django.db import connection
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from common.db import ID_IN_CHUNK
from common.locks import feed_set_lock
from feeds.models import Feed, Source
from feeds.services.sources import SourceService
from openmagpie_schema.feed import FeedInput, FeedMutationResponse, SourceSeekResult
from sources.required_settings import setup_problem

NO_X_COOKIES = {
    "TWITTER_COOKIES_JSON": "",
    "TWITTER_COOKIE_AUTH_TOKEN": "",
    "TWITTER_COOKIE_CT0": "",
    "TWITTER_COOKIES_FILE": "",
    "TWITTER_CREDENTIALS_DIR": "/nonexistent",
}


def _sub(name: str, **meta: str) -> dict:
    return {"spec": {"kind": "reddit_subreddit", "subreddit": name}, "meta": meta}


class FeedEditTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="edit@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        body = {
            "name": "Before",
            "poll_interval_seconds": 300,
            "data": {"retention_days": 30, "default_field_map": {"title": "headline"}},
            "sources": [_sub("selfhosted", team="growth"), _sub("homelab")],
        }
        response = self.client.post("/v1/feeds", body, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.feed_id = response.json()["id"]
        self.url = f"/v1/feeds/{self.feed_id}"
        # A position in the past, so "kept" is visible (new rows start now).
        self.then = timezone.now() - timedelta(days=2)
        Source.objects.filter(feed_id=self.feed_id).update(last_event_at=self.then)

    def _put(self, **changes):
        """An edit, replacing the sources (`?replace_sources=true`) when the
        changes include them, as the web's drawer does."""
        body = {
            "name": "After",
            "poll_interval_seconds": 600,
            "is_active": True,
            "data": {"retention_days": 30, "default_field_map": {"title": "headline"}},
            **changes,
        }
        url = f"{self.url}?replace_sources=true" if "sources" in changes else self.url
        return self.client.put(url, body, format="json")

    def _subreddits(self) -> dict[str, Source]:
        return {row.spec["subreddit"]: row for row in Source.objects.filter(feed_id=self.feed_id)}

    def test_settings_and_sources_save_together(self) -> None:
        response = self._put(sources=[_sub("selfhosted", team="growth"), _sub("python")])

        self.assertEqual(response.status_code, 200, response.content)
        saved = FeedMutationResponse.model_validate(response.json())
        self.assertEqual((saved.name, saved.source_count), ("After", 2))
        rows = self._subreddits()
        self.assertEqual(set(rows), {"selfhosted", "python"})
        # Kept: its polling position and tags. New: starts from now.
        self.assertEqual(rows["selfhosted"].last_event_at, self.then)
        self.assertEqual(rows["selfhosted"].meta, {"team": "growth"})
        self.assertGreater(rows["python"].last_event_at, self.then)

    def test_a_refused_source_saves_nothing(self) -> None:
        with self.settings(PRODUCT_HUNT_TOKEN=""):
            response = self._put(
                sources=[_sub("selfhosted"), {"spec": {"kind": "producthunt_launches", "topic": "ai"}}]
            )

        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("PRODUCT_HUNT_TOKEN", response.json()["sources"][0])
        self.assertEqual(Feed.objects.get(id=self.feed_id).name, "Before")
        self.assertEqual(set(self._subreddits()), {"selfhosted", "homelab"})

    def test_without_sources_the_sources_are_untouched(self) -> None:
        response = self._put()

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(Feed.objects.get(id=self.feed_id).name, "After")
        self.assertEqual(set(self._subreddits()), {"selfhosted", "homelab"})

    def test_while_another_source_change_runs_an_edit_is_refused_whole(self) -> None:
        with feed_set_lock(self.feed_id) as held:
            self.assertTrue(held)
            response = self._put(sources=[_sub("python")])

        self.assertEqual(response.status_code, 409, response.content)
        self.assertEqual(Feed.objects.get(id=self.feed_id).name, "Before")
        self.assertEqual(set(self._subreddits()), {"selfhosted", "homelab"})

    def test_the_source_lock_is_taken_before_the_edits_transaction(self) -> None:
        # Taken inside the transaction, the lock would be released before the
        # commit, letting another source change read the set mid-edit.
        from feeds.services.feeds import _service as feed_service_module

        real = feed_service_module.source_set_locked
        depths: list[int] = []

        @contextmanager
        def recording(feed_id: str):
            depths.append(len(connection.atomic_blocks))
            with real(feed_id):
                yield

        outside = len(connection.atomic_blocks)
        with mock.patch.object(feed_service_module, "source_set_locked", recording):
            response = self._put(sources=[_sub("selfhosted"), _sub("python")])

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(depths, [outside])

    def test_an_installed_clis_edit_body_leaves_the_sources_alone(self) -> None:
        # `magpie feed edit` sends FeedInput's whole dump, `"sources": []`
        # included; without the flag that must never empty the feed.
        envelope = FeedInput.model_validate(
            {"name": "After", "poll_interval_seconds": 600, "data": {"retention_days": 30}}
        )
        body = envelope.model_dump(mode="json")
        self.assertEqual(body["sources"], [])

        response = self.client.put(self.url, body, format="json")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(Feed.objects.get(id=self.feed_id).name, "After")
        rows = self._subreddits()
        self.assertEqual(set(rows), {"selfhosted", "homelab"})
        self.assertEqual(rows["selfhosted"].last_event_at, self.then)

    def test_replacing_needs_the_sources_to_replace_with(self) -> None:
        response = self.client.put(
            f"{self.url}?replace_sources=true",
            {"name": "After", "poll_interval_seconds": 600, "data": {"retention_days": 30}},
            format="json",
        )

        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("sources", response.json())
        self.assertEqual(Feed.objects.get(id=self.feed_id).name, "Before")
        self.assertEqual(set(self._subreddits()), {"selfhosted", "homelab"})

    def test_a_dry_run_changes_nothing(self) -> None:
        response = self.client.put(
            f"{self.url}?dry_run=true&replace_sources=true",
            {
                "name": "After",
                "poll_interval_seconds": 600,
                "data": {"retention_days": 30},
                "sources": [_sub("python")],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(Feed.objects.get(id=self.feed_id).name, "Before")
        self.assertEqual(set(self._subreddits()), {"selfhosted", "homelab"})
        # The answer previews the settings; its sources are still the saved ones.
        preview = FeedMutationResponse.model_validate(response.json())
        self.assertEqual((preview.name, preview.source_count), ("After", 2))

    def test_resync_moves_only_the_selected_sources_in_one_go(self) -> None:
        rows = self._subreddits()
        response = self.client.post(
            f"{self.url}/sources/seek",
            {"to": "now", "ids": [str(rows["selfhosted"].id), "not-this-feeds"]},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.content)
        result = SourceSeekResult.model_validate(response.json())
        self.assertEqual((result.advanced, result.source_count), (1, 1))
        after = self._subreddits()
        self.assertGreater(after["selfhosted"].last_event_at, self.then)
        self.assertEqual(after["homelab"].last_event_at, self.then)

    def test_resync_counts_a_repeated_id_once(self) -> None:
        # The repeat lands in a second chunk (past ID_IN_CHUNK). The API caps
        # a request at SOURCE_BATCH_MAX ids, so this calls the service.
        selfhosted = str(self._subreddits()["selfhosted"].id)
        ids = [selfhosted] + [f"missing{n}" for n in range(ID_IN_CHUNK)] + [selfhosted]
        feed = Feed.objects.get(id=self.feed_id)
        result = SourceService(account_id=feed.account_id).seek(feed, to="now", dry_run=True, ids=ids)

        self.assertEqual((result.advanced, result.source_count), (1, 1))

    def test_resync_without_ids_moves_every_source(self) -> None:
        response = self.client.post(f"{self.url}/sources/seek", {"to": "now", "dry_run": True}, format="json")

        self.assertEqual(SourceSeekResult.model_validate(response.json()).source_count, 2)


class ReadinessRuleTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="ready@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)

    def test_a_write_refuses_x_without_cookies_like_source_kinds_says(self) -> None:
        x_search = {"spec": {"kind": "twitter_search", "query": "homelab"}}
        with self.settings(**NO_X_COOKIES):
            kinds = {item["kind"]: item for item in self.client.get("/v1/source-kinds").json()["items"]}
            checked = self.client.post("/v1/feed-sources/check", {"sources": [x_search]}, format="json").json()

        self.assertFalse(kinds["twitter_search"]["ready"])
        self.assertEqual(checked["rows"][0]["status"], "invalid")
        self.assertEqual(checked["rows"][0]["error"], kinds["twitter_search"]["setup"])

    def test_a_batch_asks_each_kinds_setup_once(self) -> None:
        # X's check reads its cookie files; per row, a 1000-row paste would read
        # them (and log) 1000 times.
        rows = [{"spec": {"kind": "twitter_search", "query": f"homelab {n}"}} for n in range(3)]
        with self.settings(**NO_X_COOKIES), mock.patch("feeds.policy.setup_problem", wraps=setup_problem) as asked:
            checked = self.client.post("/v1/feed-sources/check", {"sources": rows}, format="json").json()

        asked.assert_called_once()
        self.assertEqual([row["status"] for row in checked["rows"]], ["invalid"] * 3)
        self.assertTrue(all("auth_token" in row["error"] for row in checked["rows"]))

    def test_a_broken_plugin_check_is_not_ready_not_a_500(self) -> None:
        target = "sources.connectors.rss.connector.RssConnector.setup_problem"
        with mock.patch(target, side_effect=RuntimeError("boom")), self.assertLogs("sources", "ERROR"):
            response = self.client.get("/v1/source-kinds")

        self.assertEqual(response.status_code, 200, response.content)
        rss = next(item for item in response.json()["items"] if item["kind"] == "rss")
        self.assertFalse(rss["ready"])
