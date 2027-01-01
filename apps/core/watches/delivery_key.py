"""A post's key in a delivery body, built once with the run inputs the
webhook and OpenBower senders read. The attempt records each post's key as it
was sent (`WatchActionDelivery.entry_keys`), so a run's detail finds its entry
by that recorded key, never by rebuilding it from a post retention may have
pruned."""

from __future__ import annotations

from feeds.models import FeedItem
from openmagpie_schema.configs import RssSourceSpec


def delivery_key_of(source_kind: str, external_id: str) -> str:
    """The key format: `<source kind>:<its id there>` (`hn_feed:48123`)."""
    return f"{source_kind}:{external_id}"


def delivery_key(item: FeedItem) -> str:
    """A post's key in a delivery body (a webhook item's `key`, an OpenBower
    row's `external_id`), so a receiver dedups a resend. From the typed, non-null FeedItem
    columns (NOT the opaque data dump): source_kind + external_id are exactly
    what the dump's source/external_id held (see feeds._items:
    source_kind=payload.source).

    RSS guids are chosen by each publisher, so two sources can publish the
    same one. An RSS key also carries the source's feed URL (recorded on every
    RSS payload as `feed_url`), so two publishers' entries stay apart while
    the same blog keeps one key across feeds."""
    if item.source_kind == RssSourceSpec.SOURCE_KIND:
        feed_url = item.data.get("feed_url")
        if feed_url:
            return f"{RssSourceSpec.SOURCE_KIND}:{feed_url}:{item.external_id}"
    return delivery_key_of(item.source_kind, item.external_id)
