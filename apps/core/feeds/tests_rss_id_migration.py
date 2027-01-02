"""Migration 0006 gives stored RSS items the id ingest makes (their feed's key,
then the guid), in the column and the payload; and ingest keeps two sources'
entries with one guid apart."""

import importlib
from datetime import UTC, datetime
from unittest import mock

import ulid
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase
from django.utils import timezone

from feeds.models import Feed, FeedItem
from feeds.services.feeds._items import FeedItemService
from openmagpie_schema.configs import RssSourceSpec
from sources.connectors.rss.identity import rss_external_id
from sources.connectors.rss.payloads import RssEntryPayload

_MIGRATION = importlib.import_module("feeds.migrations.0006_rss_external_id_by_feed")
_A = "https://a.example.com/feed.xml"
_B = "https://b.example.com/feed.xml"


def _apps_before_0006():
    """The models as 0006 sees them (its dependencies applied), not today's."""
    loader = MigrationExecutor(connection).loader
    return loader.project_state(_MIGRATION.Migration.dependencies).apps


class RssIdMigrationTests(TestCase):
    def setUp(self) -> None:
        self.account_id = ulid.ulid()

    def _item(self, feed_id: str, external_id: str, data: dict, kind: str = "rss") -> FeedItem:
        return FeedItem.objects.create(
            account_id=self.account_id,
            feed_id=feed_id,
            source_kind=kind,
            external_id=external_id,
            occurred_at=timezone.now(),
            data=data,
        )

    def _migrate(self) -> None:
        _MIGRATION.key_rss_items(_apps_before_0006(), None)

    def test_each_rss_item_gets_its_feeds_key(self) -> None:
        one, two = ulid.ulid(), ulid.ulid()
        a = self._item(one, "1", {"feed_url": _A, "external_id": "1", "title": "A"})
        b = self._item(two, "1", {"feed_url": _B, "external_id": "1", "title": "B"})
        self._migrate()
        for item, url in ((a, _A), (b, _B)):
            item.refresh_from_db()
            with self.subTest(url=url):
                self.assertEqual(item.external_id, rss_external_id(url, "1"))
                self.assertEqual(item.data["external_id"], item.external_id)
                self.assertEqual(item.data["title"], "B" if url == _B else "A")

    def test_it_matches_what_ingest_makes(self) -> None:
        # The migration's inline copy of the key can't drift from the app's.
        url = "http://WWW.Blog.example.com:80/feed/?tag=x"
        item = self._item(ulid.ulid(), "x" * 250, {"feed_url": url})
        self._migrate()
        item.refresh_from_db()
        self.assertEqual(item.external_id, rss_external_id(url, "x" * 250))

    def test_a_rerun_changes_nothing(self) -> None:
        item = self._item(ulid.ulid(), "/posts/hello", {"feed_url": _A, "external_id": "/posts/hello"})
        self._migrate()
        self._migrate()
        item.refresh_from_db()
        self.assertEqual(item.external_id, rss_external_id(_A, "/posts/hello"))

    def test_an_item_with_no_feed_url_keeps_its_id(self) -> None:
        item = self._item(ulid.ulid(), "7", {})
        with self.assertLogs(_MIGRATION.logger, "WARNING") as said:
            self._migrate()
        self.assertIn("1 RSS item(s)", said.output[0])
        item.refresh_from_db()
        self.assertEqual(item.external_id, "7")

    def test_a_post_stored_again_meanwhile_keeps_its_old_copy(self) -> None:
        feed_id = ulid.ulid()
        old = self._item(feed_id, "1", {"feed_url": _A})
        new = self._item(feed_id, rss_external_id(_A, "1"), {"feed_url": _A})
        with self.assertLogs(_MIGRATION.logger, "WARNING") as said:
            self._migrate()
        self.assertIn("1 RSS item(s) were stored again", said.output[0])
        old.refresh_from_db()
        new.refresh_from_db()
        self.assertEqual(old.external_id, "1")
        self.assertEqual(new.external_id, rss_external_id(_A, "1"))

    def test_other_kinds_are_left_alone(self) -> None:
        item = self._item(ulid.ulid(), "abc123", {"feed_url": _A}, kind="reddit_subreddit")
        self._migrate()
        item.refresh_from_db()
        self.assertEqual(item.external_id, "abc123")

    def test_it_works_across_batches(self) -> None:
        feed_id = ulid.ulid()
        items = [self._item(feed_id, str(n), {"feed_url": _A}) for n in range(5)]
        with mock.patch.object(_MIGRATION, "_BATCH", 2):
            self._migrate()
        for n, item in enumerate(items):
            item.refresh_from_db()
            self.assertEqual(item.external_id, rss_external_id(_A, str(n)))


class RssIngestTests(TestCase):
    def test_two_sources_with_one_guid_both_store(self) -> None:
        feed = Feed.objects.create(account_id=ulid.ulid(), user_id=ulid.ulid(), name="f", kind="curated", data={})
        service = FeedItemService(account_id=feed.account_id)
        when = datetime(2027, 1, 2, 10, 0, tzinfo=UTC)

        def entry(url: str) -> RssEntryPayload:
            return RssEntryPayload(
                external_id=rss_external_id(url, "1"),
                kind=RssEntryPayload.PAYLOAD_KIND,
                occurred_at=when,
                source=RssSourceSpec.SOURCE_KIND,
                title="Hello",
                feed_url=url,
            )

        service.record_items(feed, source_label="A", payloads=[entry(_A)])
        service.record_items(feed, source_label="B", payloads=[entry(_B)])
        self.assertEqual(FeedItem.objects.filter(feed_id=feed.id, source_kind="rss").count(), 2)
