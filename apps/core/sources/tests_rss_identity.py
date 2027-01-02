"""An RSS item's id carries its feed's key: two blogs' entries with one guid
get two ids, one blog read at two spellings of its URL gets one."""

from types import SimpleNamespace

from django.test import SimpleTestCase

from openmagpie_schema.configs import RssSourceSpec
from sources.connectors.rss.identity import EXTERNAL_ID_MAX, feed_key, rss_external_id
from sources.connectors.rss.payloads import RssEntryPayload


class _Entry(SimpleNamespace):
    """A feedparser entry: read by key, missing keys empty."""

    def get(self, key, default=None):
        return getattr(self, key, default)


def _entry(**fields) -> _Entry:
    return _Entry(
        published_parsed="Tue, 02 Jan 2027 10:00:00 GMT", title="A post", link="https://a.example.com/p", **fields
    )


class FeedKeyTests(SimpleTestCase):
    def test_spellings_of_one_feed_share_a_key(self) -> None:
        one = feed_key("https://blog.example.com/feed.xml")
        for same in (
            "http://blog.example.com/feed.xml",
            "https://Blog.Example.com/feed.xml",
            "https://www.blog.example.com/feed.xml",
            "https://blog.example.com/feed.xml/",
            "https://blog.example.com:443/feed.xml",
            "https://blog.example.com/feed.xml#top",
            " https://blog.example.com/feed.xml ",
        ):
            with self.subTest(same=same):
                self.assertEqual(feed_key(same), one)

    def test_other_feeds_get_other_keys(self) -> None:
        one = feed_key("https://blog.example.com/feed.xml")
        for other in (
            "https://blog.example.com/other.xml",
            "https://blog.example.com/feed.xml?tag=news",
            "https://blog.example.com:8443/feed.xml",
            "https://other.example.com/feed.xml",
        ):
            with self.subTest(other=other):
                self.assertNotEqual(feed_key(other), one)

    def test_a_key_hides_the_url(self) -> None:
        key = feed_key("https://blog.example.com/feed.xml?token=secret")
        self.assertRegex(key, r"^[0-9a-f]{12}$")


class RssExternalIdTests(SimpleTestCase):
    def test_the_id_is_the_key_then_the_guid(self) -> None:
        url = "https://blog.example.com/feed.xml"
        self.assertEqual(rss_external_id(url, "/posts/hello"), f"{feed_key(url)}:/posts/hello")

    def test_a_guid_too_long_for_the_column_is_hashed(self) -> None:
        url = "https://blog.example.com/feed.xml"
        long_id = rss_external_id(url, "x" * 300)
        self.assertLessEqual(len(long_id), EXTERNAL_ID_MAX)
        self.assertRegex(long_id, rf"^{feed_key(url)}:sha256:[0-9a-f]{{64}}$")
        # The same long guid always gets the same id, another one another.
        self.assertEqual(rss_external_id(url, "x" * 300), long_id)
        self.assertNotEqual(rss_external_id(url, "y" * 300), long_id)

    def test_the_longest_guid_that_fits_is_kept(self) -> None:
        url = "https://blog.example.com/feed.xml"
        guid = "g" * (EXTERNAL_ID_MAX - len(feed_key(url)) - 1)
        self.assertEqual(rss_external_id(url, guid), f"{feed_key(url)}:{guid}")


class EntryIdTests(SimpleTestCase):
    def _payload(self, url: str, entry: _Entry, field_map: dict[str, str] | None = None) -> RssEntryPayload:
        payload, missing = RssEntryPayload.from_feedparser_entry(entry, RssSourceSpec(url=url), field_map or {})
        self.assertEqual(missing, "")
        assert payload is not None
        return payload

    def test_two_blogs_with_one_guid_get_two_ids(self) -> None:
        a = self._payload("https://a.example.com/feed.xml", _entry(id="1"))
        b = self._payload("https://b.example.com/feed.xml", _entry(id="1"))
        self.assertNotEqual(a.external_id, b.external_id)
        self.assertEqual(a.external_id, rss_external_id("https://a.example.com/feed.xml", "1"))

    def test_a_field_map_override_picks_the_guid(self) -> None:
        url = "https://pod.example.com/feed.xml"
        payload = self._payload(url, _entry(id="ignored", episode="ep-7"), {"external_id": "episode"})
        self.assertEqual(payload.external_id, rss_external_id(url, "ep-7"))

    def test_an_entry_without_a_guid_is_skipped(self) -> None:
        payload, missing = RssEntryPayload.from_feedparser_entry(
            _entry(), RssSourceSpec(url="https://a.example.com/feed.xml"), {}
        )
        self.assertIsNone(payload)
        self.assertEqual(missing, "external_id")

    def test_the_sample_has_the_real_shape(self) -> None:
        sample = RssEntryPayload.sample()
        self.assertEqual(sample.external_id, rss_external_id(sample.feed_url, "https://example.com/news/article-1"))
