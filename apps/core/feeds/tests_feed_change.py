"""`PATCH /v1/feeds/<id>` (`FeedChangeOperation`): pause and resume, and with
`resync_from`, a paused feed resumes and its sources move to the chosen time
in one step."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, Source
from feeds.operations.change import FeedChangeOperation
from feeds.services.sources import SourceService
from openmagpie_schema.feed_change import FeedChangeInput


class FeedChangeTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="feed-change@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        resp = self.client.post(
            "/v1/feeds",
            {
                "name": "f",
                "kind": "curated",
                "poll_interval_seconds": 300,
                "data": {"retention_days": 10},
                "sources": [{"spec": {"kind": "rss", "url": "https://a.test/rss", "name": "A"}}],
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        self.feed_id = resp.json()["id"]
        self.url = f"/v1/feeds/{self.feed_id}"
        self.assertEqual(self.client.patch(self.url, {"is_active": False}, format="json").status_code, 200)

    def _resume(self, resync_from: str):
        return self.client.patch(self.url, {"is_active": True, "resync_from": resync_from}, format="json")

    def _active(self) -> bool:
        return Feed.objects.get(id=self.feed_id).is_active

    def _wm(self) -> datetime:
        value = Source.objects.get(feed_id=self.feed_id).last_event_at
        assert value is not None
        return value

    def test_a_paused_feed_resumes_with_its_sources_at_the_chosen_time(self) -> None:
        before = datetime.now(UTC)
        resp = self._resume("2h")
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        # The answer is the feed, running, and the time its sources moved to.
        self.assertEqual((body["id"], body["is_active"]), (self.feed_id, True))
        resynced_to = datetime.fromisoformat(body["resynced_to"])
        self.assertAlmostEqual(resynced_to.timestamp(), (before - timedelta(hours=2)).timestamp(), delta=5)
        self.assertTrue(self._active())
        # At 2h ago, not moved to now by the resume.
        self.assertEqual(self._wm(), resynced_to)

    def test_a_plain_resume_answers_no_resync(self) -> None:
        resp = self.client.patch(self.url, {"is_active": True, "resync_from": None}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertIsNone(resp.json()["resynced_to"])
        self.assertTrue(self._active())

    def test_a_refused_time_leaves_the_feed_paused_and_its_sources_alone(self) -> None:
        mark = self._wm()
        resp = self._resume("30d")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(list(resp.json()), ["resync_from"])
        # Its words name no field: each client shows them under its own label.
        self.assertTrue(
            resp.json()["resync_from"][0].startswith("That's further back than this feed keeps"), resp.content
        )
        self.assertNotIn("resync_from", resp.json()["resync_from"][0])
        self.assertFalse(self._active())
        self.assertEqual(self._wm(), mark)

    def test_a_future_or_malformed_time_is_refused_at_resync_from(self) -> None:
        mark = self._wm()
        future = (timezone.now() + timedelta(days=1)).isoformat()
        for value, words in (
            (future, "That's in the future. Pick a time up to now."),
            ("last tuesday", "last tuesday"),
        ):
            with self.subTest(value=value):
                resp = self._resume(value)
                self.assertEqual(resp.status_code, 400, resp.content)
                self.assertEqual(list(resp.json()), ["resync_from"])
                self.assertIn(words, resp.json()["resync_from"][0])
                self.assertFalse(self._active())
                self.assertEqual(self._wm(), mark)

    def test_resync_from_needs_is_active_true(self) -> None:
        # Checked before its value, as the watch's occurred_since is.
        for value in ("2h", " "):
            with self.subTest(value=value):
                resp = self.client.patch(self.url, {"is_active": False, "resync_from": value}, format="json")
                self.assertEqual(resp.status_code, 400, resp.content)
                self.assertEqual(resp.json(), {"resync_from": ["Send it with is_active: true."]})

    def test_a_blank_resync_from_is_refused(self) -> None:
        resp = self._resume(" ")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json(), {"resync_from": ["Can't be blank."]})
        self.assertFalse(self._active())

    def test_a_dry_run_is_refused_not_applied(self) -> None:
        mark = self._wm()
        for url, body in (
            (f"{self.url}?dry_run=true", {"is_active": True, "resync_from": "2h"}),
            (self.url, {"is_active": True, "resync_from": "2h", "dry_run": True}),
        ):
            resp = self.client.patch(url, body, format="json")
            self.assertEqual(resp.status_code, 400, resp.content)
            self.assertEqual(resp.json(), {"detail": "A pause or resume can't be previewed. Send it without dry_run."})
        self.assertFalse(self._active())
        self.assertEqual(self._wm(), mark)

    def test_a_body_dry_run_that_is_not_true_is_no_dry_run(self) -> None:
        # A body's dry_run is a JSON bool: false, or a string, asks for none.
        for dry_run in (False, "false"):
            with self.subTest(dry_run=dry_run):
                self.client.patch(self.url, {"is_active": False}, format="json")
                resp = self.client.patch(self.url, {"is_active": True, "dry_run": dry_run}, format="json")
                self.assertEqual(resp.status_code, 200, resp.content)
                self.assertTrue(self._active())

    def test_is_active_is_required(self) -> None:
        resp = self.client.patch(self.url, {"resync_from": "2h"}, format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(list(resp.json()), ["is_active"])
        self.assertFalse(self._active())

    def test_a_feed_paused_after_the_request_read_it_is_resumed(self) -> None:
        # The request's copy says running; the row was paused since.
        feed = Feed.objects.get(id=self.feed_id)
        feed.is_active = True
        FeedChangeOperation(feed, FeedChangeInput(is_active=True, resync_from="2h")).run()
        self.assertTrue(self._active())
        self.assertAlmostEqual(self._wm().timestamp(), (datetime.now(UTC) - timedelta(hours=2)).timestamp(), delta=5)

    def test_a_running_feed_just_resyncs(self) -> None:
        resp = self.client.patch(self.url, {"is_active": True}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        with patch.object(SourceService, "start_from_now") as start_from_now:
            resp = self._resume("1h")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertTrue(self._active())
        # Already running: nothing moves its sources to now first.
        start_from_now.assert_not_called()
        self.assertAlmostEqual(self._wm().timestamp(), (datetime.now(UTC) - timedelta(hours=1)).timestamp(), delta=5)

    def test_a_feed_of_a_kind_with_no_sources_to_move_stays_paused(self) -> None:
        Feed.objects.filter(id=self.feed_id).update(kind="other")
        mark = self._wm()
        for body in ({"is_active": True, "resync_from": "2h"}, {"is_active": True}):
            resp = self.client.patch(self.url, body, format="json")
            self.assertEqual(resp.status_code, 400, resp.content)
            self.assertIn("detail", resp.json())
            self.assertFalse(self._active())
        self.assertEqual(self._wm(), mark)

    def test_the_resync_endpoint_doesnt_resume(self) -> None:
        # An unknown `resume` key is ignored: a paused feed is still the 409.
        resp = self.client.post(f"{self.url}/sources/seek", {"to": "2h", "resume": True}, format="json")
        self.assertEqual(resp.status_code, 409, resp.content)
        self.assertFalse(self._active())
