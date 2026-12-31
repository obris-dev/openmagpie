"""RSS delivery keys carry the source's feed URL, so two publishers' entries
with the same guid stay distinct in delivery bodies; other kinds keep their
global ids' keys."""

from django.test import SimpleTestCase

from feeds.models import FeedItem
from watches.delivery_key import delivery_key


class DeliveryKeyTests(SimpleTestCase):
    def test_rss_posts_from_different_sources_do_not_share_a_key(self) -> None:
        first = FeedItem(source_kind="rss", external_id="1", data={"feed_url": "https://one.test/feed.xml"})
        second = FeedItem(source_kind="rss", external_id="1", data={"feed_url": "https://two.test/feed.xml"})
        self.assertEqual(delivery_key(first), "rss:https://one.test/feed.xml:1")
        self.assertNotEqual(delivery_key(first), delivery_key(second))
        same_blog = FeedItem(source_kind="rss", external_id="1", data={"feed_url": "https://one.test/feed.xml"})
        self.assertEqual(delivery_key(first), delivery_key(same_blog))
        hn = FeedItem(source_kind="hn_feed", external_id="1", data={"feed_url": "https://one.test/feed.xml"})
        self.assertEqual(delivery_key(hn), "hn_feed:1")
