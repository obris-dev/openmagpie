"""Replacing a feed's sources matches the stored ones by their CURRENT hash,
recomputed from each stored spec, not the stored `spec_hash` column, which
goes stale when a spec model changes (a defaulted field added, a
normalization changed). Trusting the column would read every such source as
removed and added back, resetting its polling position."""

from datetime import timedelta

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from feeds.models import Source
from feeds.services._source_rows import _hash_spec
from openmagpie_schema.feed import SourceInput, SourceSetResult

SELFHOSTED = {"kind": "reddit_subreddit", "subreddit": "selfhosted"}
STALE = "0" * 64


class StoredHashTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="hash@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        body = {
            "name": "Hashed",
            "poll_interval_seconds": 300,
            "data": {"retention_days": 30},
            "sources": [{"spec": SELFHOSTED}],
        }
        response = self.client.post("/v1/feeds", body, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.feed_id = response.json()["id"]
        self.url = f"/v1/feeds/{self.feed_id}/sources"
        self.row = Source.objects.get(feed_id=self.feed_id)
        self.then = timezone.now() - timedelta(days=3)
        self.current = _hash_spec(SourceInput.model_validate({"spec": SELFHOSTED}).spec)

    def _replace(self, *, dry_run: bool = False) -> SourceSetResult:
        response = self.client.put(self.url, {"sources": [{"spec": SELFHOSTED}], "dry_run": dry_run}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        return SourceSetResult.model_validate(response.json())

    def test_a_stale_stored_hash_is_still_the_same_source_and_is_corrected(self) -> None:
        Source.objects.filter(id=self.row.id).update(spec_hash=STALE, last_event_at=self.then)

        preview = self._replace(dry_run=True)
        result = self._replace()

        for answer in (preview, result):
            self.assertEqual((answer.added, answer.removed, answer.persisted), (0, 0, 1))
        kept = Source.objects.get(feed_id=self.feed_id)
        self.assertEqual(kept.id, self.row.id)
        self.assertEqual(kept.last_event_at, self.then)
        self.assertEqual(kept.spec_hash, self.current)

    def test_two_stored_rows_that_are_now_one_source_become_one(self) -> None:
        # Stored before subreddit names were lowercased: both rows carry old
        # hashes, and the second now reads as the same source as the first.
        Source.objects.filter(id=self.row.id).update(spec_hash="1" * 64, last_event_at=self.then)
        Source.objects.create(
            account_id=self.row.account_id,
            feed_id=self.feed_id,
            kind=self.row.kind,
            spec={**SELFHOSTED, "subreddit": "SelfHosted"},
            spec_hash=STALE,
            last_event_at=self.then,
        )

        result = self._replace()

        self.assertEqual((result.added, result.removed, result.persisted), (0, 1, 1))
        kept = Source.objects.get(feed_id=self.feed_id)
        self.assertEqual((kept.id, kept.last_event_at, kept.spec_hash), (self.row.id, self.then, self.current))

    def test_queries_dont_grow_with_the_rows_that_change(self) -> None:
        def replace_counting(names: list[str]) -> int:
            sources = [{"spec": {**SELFHOSTED, "subreddit": name}, "meta": {"tag": "new"}} for name in names]
            self.client.put(self.url, {"sources": sources}, format="json")  # the feed now has these
            # Every row gets its own stale hash and old tags, so the replace
            # below corrects and refreshes all of them.
            for n, row in enumerate(Source.objects.filter(feed_id=self.feed_id)):
                Source.objects.filter(id=row.id).update(spec_hash=f"{n:064d}", meta={})
            with CaptureQueriesContext(connection) as queries:
                self.client.put(self.url, {"sources": sources}, format="json")
            return len(queries)

        self.assertEqual(replace_counting(["a", "b"]), replace_counting(["a", "b", "c", "d", "e"]))
