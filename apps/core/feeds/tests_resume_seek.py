"""`POST /v1/feeds/<id>/sources/seek` with `resume: true`: a paused feed resumes
and its sources move to the chosen time in one step (`FeedSeekOperation`)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, Source
from feeds.services.sources import SourceService


class ResumeSeekTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="resume-seek@example.com", password="Str0ng-Passw0rd!").run()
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
        self.url = f"/v1/feeds/{self.feed_id}/sources/seek"
        self.assertEqual(
            self.client.patch(f"/v1/feeds/{self.feed_id}", {"is_active": False}, format="json").status_code, 200
        )

    def _active(self) -> bool:
        return Feed.objects.get(id=self.feed_id).is_active

    def _wm(self) -> datetime:
        value = Source.objects.get(feed_id=self.feed_id).last_event_at
        assert value is not None
        return value

    def test_a_paused_feed_resumes_with_its_sources_at_the_chosen_time(self) -> None:
        before = datetime.now(UTC)
        resp = self.client.post(self.url, {"to": "2h", "resume": True}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertTrue(self._active())
        # At 2h ago, not moved to now by the resume.
        self.assertAlmostEqual(self._wm().timestamp(), (before - timedelta(hours=2)).timestamp(), delta=5)

    def test_a_refused_time_leaves_the_feed_paused_and_its_sources_alone(self) -> None:
        mark = self._wm()
        resp = self.client.post(self.url, {"to": "30d", "resume": True}, format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("to", resp.json())
        self.assertFalse(self._active())
        self.assertEqual(self._wm(), mark)

    def test_a_resume_cant_be_previewed(self) -> None:
        resp = self.client.post(self.url, {"to": "2h", "resume": True, "dry_run": True}, format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json(), {"resume": ["A resume can't be previewed. Send it without dry_run."]})
        self.assertFalse(self._active())

    def test_a_resume_moves_every_source(self) -> None:
        source_id = Source.objects.get(feed_id=self.feed_id).id
        resp = self.client.post(self.url, {"to": "2h", "resume": True, "ids": [source_id]}, format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json(), {"resume": ["A resume resyncs every source. Send it without ids."]})
        self.assertFalse(self._active())

    def test_a_resume_counts_from_the_resumes_now(self) -> None:
        # Paused at 3h ago: going to 2h ago would be an advance from there,
        # but the resume moves the source to now first, so it's a rewind.
        Source.objects.filter(feed_id=self.feed_id).update(last_event_at=datetime.now(UTC) - timedelta(hours=3))
        resp = self.client.post(self.url, {"to": "2h", "resume": True}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        self.assertEqual((body["rewound"], body["advanced"], body["source_count"]), (1, 0, 1))

    def test_a_feed_paused_after_the_page_read_it_is_resumed(self) -> None:
        # The request's copy says running; the row was paused since.
        from feeds.operations.seek import FeedSeekOperation

        feed = Feed.objects.get(id=self.feed_id)
        feed.is_active = True
        FeedSeekOperation(feed).run(to="2h", resume=True)
        self.assertTrue(self._active())
        self.assertAlmostEqual(self._wm().timestamp(), (datetime.now(UTC) - timedelta(hours=2)).timestamp(), delta=5)

    def test_a_running_feed_just_seeks(self) -> None:
        resp = self.client.patch(f"/v1/feeds/{self.feed_id}", {"is_active": True}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        with patch.object(SourceService, "start_from_now") as start_from_now:
            resp = self.client.post(self.url, {"to": "1h", "resume": True}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertTrue(self._active())
        # Already running: nothing moves its sources to now first.
        start_from_now.assert_not_called()
        self.assertAlmostEqual(self._wm().timestamp(), (datetime.now(UTC) - timedelta(hours=1)).timestamp(), delta=5)

    def test_a_feed_of_a_kind_with_no_sources_to_move_stays_paused(self) -> None:
        Feed.objects.filter(id=self.feed_id).update(kind="other")
        mark = self._wm()
        resp = self.client.post(self.url, {"to": "2h", "resume": True}, format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertFalse(self._active())
        self.assertEqual(self._wm(), mark)

    def test_without_resume_a_paused_feed_is_still_refused(self) -> None:
        resp = self.client.post(self.url, {"to": "2h"}, format="json")
        self.assertEqual(resp.status_code, 409, resp.content)
        self.assertFalse(self._active())
