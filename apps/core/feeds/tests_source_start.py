"""A new source's chosen start (`last_event_at`): any past time on a feed that
has never polled (nothing recorded, so nothing pruned); no further back than
the feed keeps items once it has polled; never on a paused feed, never in the
future. Checked the same on a create (and its dry run), an edit that replaces
the sources (and its dry run) and `PUT .../sources` (and its dry run); a source
already on the feed keeps its place."""

from datetime import UTC, datetime, timedelta

from django.test import TestCase
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, Source

RETENTION_DAYS = 3
FEED = {"name": "f", "kind": "curated", "poll_interval_seconds": 300, "data": {"retention_days": RETENTION_DAYS}}
SPEC_A = {"kind": "rss", "url": "https://a.test/rss", "name": "A"}
SPEC_B = {"kind": "rss", "url": "https://b.test/rss", "name": "B"}
TOO_FAR = f"B can start at most {RETENTION_DAYS} days back: remove its last_event_at to start it from now."
PAUSED = "A can't take a start on a paused feed: remove its last_event_at, or turn the feed on first."


def _ago(**delta: float) -> str:
    return (datetime.now(UTC) - timedelta(**delta)).isoformat()


class SourceStartTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="start@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _create(self, last_event_at: str, *, dry_run: bool = False, is_active: bool = True):
        url = "/v1/feeds?dry_run=true" if dry_run else "/v1/feeds"
        body = {**FEED, "is_active": is_active, "sources": [{"spec": SPEC_A, "last_event_at": last_event_at}]}
        return self.client.post(url, body, format="json")

    def _polled_feed(self) -> str:
        feed_id = self._create(_ago(hours=1)).json()["id"]
        Feed.objects.filter(id=feed_id).update(last_polled_at=datetime.now(UTC))
        return feed_id

    def _replace(self, feed_id: str, sources: list, *, dry_run: bool = False, is_active: bool = True):
        url = f"/v1/feeds/{feed_id}?replace_sources=true" + ("&dry_run=true" if dry_run else "")
        return self.client.put(url, {**FEED, "is_active": is_active, "sources": sources}, format="json")

    def test_a_new_feed_takes_any_past_start(self) -> None:
        # Never polled: nothing recorded, so nothing pruned a deep start could bring back.
        start = _ago(days=RETENTION_DAYS * 10)
        resp = self._create(start)
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(Source.objects.get(feed_id=resp.json()["id"]).last_event_at, datetime.fromisoformat(start))
        self.assertEqual(self._create(start, dry_run=True).status_code, 200)

    def test_a_future_start_is_refused_by_the_create_and_its_dry_run(self) -> None:
        for dry_run in (False, True):
            with self.subTest(dry_run=dry_run):
                resp = self._create((datetime.now(UTC) + timedelta(hours=1)).isoformat(), dry_run=dry_run)
                self.assertEqual(resp.status_code, 400, resp.content)
                self.assertIn("A can't start in the future.", resp.json()["sources"][0])
        self.assertFalse(Feed.objects.exists())

    def test_a_paused_feed_takes_no_start(self) -> None:
        for dry_run in (False, True):
            with self.subTest(dry_run=dry_run):
                resp = self._create(_ago(hours=1), dry_run=dry_run, is_active=False)
                self.assertEqual(resp.status_code, 400, resp.content)
                self.assertEqual(resp.json()["sources"], [PAUSED])
        self.assertFalse(Feed.objects.exists())

    def test_resuming_and_adding_in_one_edit_keeps_the_start(self) -> None:
        feed_id = self.client.post("/v1/feeds", {**FEED, "is_active": False}, format="json").json()["id"]
        start = _ago(hours=2)
        resp = self._replace(feed_id, [{"spec": SPEC_B, "last_event_at": start}])
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(Source.objects.get(feed_id=feed_id).last_event_at, datetime.fromisoformat(start))

    def test_an_edit_that_pauses_and_adds_takes_no_start(self) -> None:
        feed_id = self._create(_ago(hours=1)).json()["id"]
        resp = self._replace(
            feed_id, [{"spec": SPEC_A}, {"spec": SPEC_B, "last_event_at": _ago(hours=1)}], is_active=False
        )
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json()["sources"], [PAUSED.replace("A ", "B ", 1)])
        # The refusal saves nothing: the feed is still on, with its one source.
        self.assertTrue(Feed.objects.get(id=feed_id).is_active)
        self.assertEqual(Source.objects.filter(feed_id=feed_id).count(), 1)

    def test_an_edit_dry_run_that_resumes_and_adds_takes_the_start(self) -> None:
        feed_id = self.client.post("/v1/feeds", {**FEED, "is_active": False}, format="json").json()["id"]
        resp = self._replace(feed_id, [{"spec": SPEC_B, "last_event_at": _ago(hours=2)}], dry_run=True)
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertFalse(Feed.objects.get(id=feed_id).is_active)

    def test_a_polled_feed_refuses_a_start_past_what_it_keeps_on_every_edit_and_preview(self) -> None:
        feed_id = self._polled_feed()
        sources = [{"spec": SPEC_A}, {"spec": SPEC_B, "last_event_at": _ago(days=RETENTION_DAYS, hours=1)}]
        for label, resp in (
            ("edit", self._replace(feed_id, sources)),
            ("edit dry run", self._replace(feed_id, sources, dry_run=True)),
            ("put", self.client.put(f"/v1/feeds/{feed_id}/sources", {"sources": sources}, format="json")),
            (
                "put dry run",
                self.client.put(f"/v1/feeds/{feed_id}/sources", {"sources": sources, "dry_run": True}, format="json"),
            ),
        ):
            with self.subTest(label):
                self.assertEqual(resp.status_code, 400, resp.content)
                self.assertEqual(resp.json()["sources"], [TOO_FAR])
        self.assertEqual(Source.objects.filter(feed_id=feed_id).count(), 1)
        inside = [{"spec": SPEC_A}, {"spec": SPEC_B, "last_event_at": _ago(days=RETENTION_DAYS - 1)}]
        self.assertEqual(self._replace(feed_id, inside).status_code, 200)

    def test_every_refused_start_is_named(self) -> None:
        feed_id = self._polled_feed()
        old = _ago(days=RETENTION_DAYS + 1)
        sources = [
            {"spec": {**SPEC_A, "url": f"https://n{i}.test/rss", "name": f"N{i}"}, "last_event_at": old}
            for i in range(7)
        ]
        resp = self.client.put(f"/v1/feeds/{feed_id}/sources", {"sources": sources}, format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        text = resp.json()["sources"][0]
        # The first five as sent, then the count of the rest.
        self.assertEqual([f"N{i} can start" in text for i in range(7)], [True] * 5 + [False] * 2)
        self.assertTrue(text.endswith("And 2 more."))

    def test_an_exported_file_with_an_edited_source_is_refused_saying_what_to_do(self) -> None:
        # `feed source export` writes each source's mark; editing a row's spec
        # makes it a new source carrying that mark, checked like a typed start.
        feed_id = self._polled_feed()
        edited = {"spec": {**SPEC_A, "url": "https://a.test/feed.xml"}, "last_event_at": _ago(days=RETENTION_DAYS + 5)}
        resp = self.client.put(f"/v1/feeds/{feed_id}/sources", {"sources": [edited]}, format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(
            resp.json()["sources"],
            [f"A can start at most {RETENTION_DAYS} days back: remove its last_event_at to start it from now."],
        )
        Feed.objects.filter(id=feed_id).update(is_active=False)
        edited["last_event_at"] = _ago(hours=1)
        resp = self.client.put(f"/v1/feeds/{feed_id}/sources", {"sources": [edited]}, format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json()["sources"], [PAUSED])
        # Doing what the message says: without the mark, the edited source goes in.
        del edited["last_event_at"]
        resp = self.client.put(f"/v1/feeds/{feed_id}/sources", {"sources": [edited]}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)

    def test_a_create_and_its_dry_run_keep_the_first_of_a_repeated_source(self) -> None:
        # The later copy's future start is dropped with the copy, by both.
        later = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
        body = {**FEED, "sources": [{"spec": SPEC_A}, {"spec": SPEC_A, "last_event_at": later}]}
        preview = self.client.post("/v1/feeds?dry_run=true", body, format="json")
        self.assertEqual(preview.status_code, 200, preview.content)
        self.assertEqual(preview.json()["source_count"], 1)
        self.assertEqual(self.client.post("/v1/feeds", body, format="json").status_code, 201)

    def test_a_source_already_on_the_feed_keeps_its_place(self) -> None:
        feed_id = self._polled_feed()
        before = Source.objects.get(feed_id=feed_id).last_event_at
        old = _ago(days=RETENTION_DAYS + 1)
        kept = self.client.put(
            f"/v1/feeds/{feed_id}/sources", {"sources": [{"spec": SPEC_A, "last_event_at": old}]}, format="json"
        )
        self.assertEqual(kept.status_code, 200, kept.content)
        self.assertEqual(Source.objects.get(feed_id=feed_id).last_event_at, before)
