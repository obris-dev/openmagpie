"""A feed resume starts from now: its sources move past what was published
while it was paused (as a source just added does), so the next poll collects
only new posts. A rewind (`sources/seek`) is how to collect the rest."""

from datetime import UTC, datetime, timedelta

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, Source
from feeds.services import FeedService

PAST = datetime.now(UTC).replace(microsecond=0) - timedelta(days=3)


class FeedResumeTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="resume@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        resp = self.client.post(
            "/v1/feeds",
            {
                "name": "f",
                "kind": "curated",
                "poll_interval_seconds": 300,
                "data": {"retention_days": 10},
                "is_active": False,
                "sources": [{"spec": {"kind": "rss", "url": "https://a.test/rss", "name": "A"}}],
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        self.feed_id = resp.json()["id"]
        # A paused feed takes no chosen start (a resume would drop it), so the
        # mark it had before pausing is set on the row.
        Source.objects.filter(feed_id=self.feed_id).update(last_event_at=PAST)
        self.url = f"/v1/feeds/{self.feed_id}"

    def _mark(self) -> datetime:
        value = Source.objects.get(feed_id=self.feed_id).last_event_at
        assert value is not None
        return value

    def _put(self, *, is_active: bool) -> None:
        body = {"name": "f", "kind": "curated", "poll_interval_seconds": 300, "data": {"retention_days": 10}}
        resp = self.client.put(self.url, {**body, "is_active": is_active}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)

    def test_a_resume_moves_the_sources_to_now(self) -> None:
        before = timezone.now()
        resp = self.client.patch(self.url, {"is_active": True}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertGreaterEqual(self._mark(), before)

    def test_a_late_second_resume_keeps_a_resync_made_after_the_first(self) -> None:
        # Both requests read the feed paused; between them the first resumed
        # it and someone resynced. The late one must not move the sources.
        svc = FeedService(account_id=str(Feed.objects.get(id=self.feed_id).account_id))
        first, second = svc.get(self.feed_id), svc.get(self.feed_id)
        svc.set_active(first, is_active=True)
        Source.objects.filter(feed_id=self.feed_id).update(last_event_at=PAST)  # the resync

        svc.set_active(second, is_active=True)
        self.assertTrue(svc.get(self.feed_id).is_active)
        self.assertEqual(self._mark(), PAST)

    def test_a_resume_read_as_running_but_paused_since_still_starts_from_now(self) -> None:
        # The request read the feed running; it was paused before the write.
        svc = FeedService(account_id=str(Feed.objects.get(id=self.feed_id).account_id))
        svc.set_active(svc.get(self.feed_id), is_active=True)
        stale = svc.get(self.feed_id)
        Feed.objects.filter(id=self.feed_id).update(is_active=False)
        Source.objects.filter(feed_id=self.feed_id).update(last_event_at=PAST)

        before = timezone.now()
        svc.set_active(stale, is_active=True)
        self.assertTrue(svc.get(self.feed_id).is_active)
        self.assertGreaterEqual(self._mark(), before)

    def test_a_pause_leaves_the_sources_where_they_are(self) -> None:
        self.client.patch(self.url, {"is_active": True}, format="json")
        mark = self._mark()
        self.client.patch(self.url, {"is_active": False}, format="json")
        self.assertEqual(self._mark(), mark)

    def test_an_active_feed_set_active_again_keeps_its_place(self) -> None:
        self.client.patch(self.url, {"is_active": True}, format="json")
        Source.objects.filter(feed_id=self.feed_id).update(last_event_at=PAST)
        self.client.patch(self.url, {"is_active": True}, format="json")
        self.assertEqual(self._mark(), PAST)

    def test_an_edit_turning_the_feed_on_is_a_resume(self) -> None:
        before = timezone.now()
        self._put(is_active=True)
        self.assertGreaterEqual(self._mark(), before)

    def test_an_edit_of_a_paused_feed_leaves_the_sources(self) -> None:
        self._put(is_active=False)
        self.assertEqual(self._mark(), PAST)

    def test_an_edit_replacing_the_sources_while_resuming_starts_them_all_now(self) -> None:
        # The kept source moves with the resume and the replace doesn't put it
        # back; the added one starts now like any added source.
        before = timezone.now()
        body = {
            "name": "f",
            "kind": "curated",
            "poll_interval_seconds": 300,
            "data": {"retention_days": 10},
            "is_active": True,
            "sources": [
                {"spec": {"kind": "rss", "url": "https://a.test/rss", "name": "A"}},
                {"spec": {"kind": "rss", "url": "https://b.test/rss", "name": "B"}},
            ],
        }
        resp = self.client.put(f"{self.url}?replace_sources=true", body, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        marks = list(Source.objects.filter(feed_id=self.feed_id).values_list("last_event_at", flat=True))
        self.assertEqual(len(marks), 2)
        for mark in marks:
            assert mark is not None
            self.assertGreaterEqual(mark, before)

    def test_a_resume_and_an_edit_each_write_the_feed_row_once(self) -> None:
        table = Feed._meta.db_table

        def feed_row_writes(method: str, body: dict) -> int:
            with CaptureQueriesContext(connection) as ctx:
                resp = getattr(self.client, method)(self.url, body, format="json")
            self.assertEqual(resp.status_code, 200, resp.content)
            return sum(1 for q in ctx.captured_queries if q["sql"].startswith(f'UPDATE "{table}"'))

        self.assertEqual(feed_row_writes("patch", {"is_active": True}), 1)
        self.client.patch(self.url, {"is_active": False}, format="json")
        body = {"name": "f2", "kind": "curated", "poll_interval_seconds": 300, "data": {"retention_days": 10}}
        self.assertEqual(feed_row_writes("put", {**body, "is_active": True}), 1)

    # ── a paused feed takes no seek (the resume would undo it) ──────────

    def _source_id(self) -> str:
        return str(Source.objects.get(feed_id=self.feed_id).id)

    def test_a_seek_on_a_paused_feed_is_refused_and_moves_nothing(self) -> None:
        cases = (
            # Feed-wide, a resume can resync in one step; for one source,
            # that would move every source, so it's resume, then resync.
            (f"{self.url}/sources/seek", "Resume it with a time to resync from"),
            (f"/v1/feed-sources/{self._source_id()}/seek", "Resume the feed, then resync this source."),
        )
        for url, words in cases:
            for dry_run in (False, True):
                resp = self.client.post(url, {"to": "1d", "dry_run": dry_run}, format="json")
                self.assertEqual(resp.status_code, 409, resp.content)
                body = resp.json()
                self.assertEqual((body["error"], body["feed_id"]), ("feed_paused", self.feed_id))
                self.assertIn(words, body["detail"])
        self.assertEqual(self._mark(), PAST)

    def test_a_seek_after_the_resume_keeps_its_place(self) -> None:
        self.client.patch(self.url, {"is_active": True}, format="json")
        resp = self.client.post(f"{self.url}/sources/seek", {"to": "2d"}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertLess(self._mark(), timezone.now() - timedelta(days=1))
