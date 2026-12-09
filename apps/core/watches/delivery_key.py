"""A post's key in a delivery body, built once with the run inputs the
webhook and OpenBower senders read. The attempt records each post's key as it
was sent (`WatchActionDelivery.entry_keys`), so a run's detail finds its entry
by that recorded key, never by rebuilding it from a post retention may have
pruned."""

from __future__ import annotations

from feeds.models import FeedItem


def delivery_key(item: FeedItem) -> str:
    """A post's key in a delivery body (a webhook item's `key`, an OpenBower
    row's `external_id`), so a receiver dedups a resend. From the typed, non-null FeedItem
    columns (NOT the opaque data dump): source_kind + external_id are exactly
    what the dump's source/external_id held (see feeds._items:
    source_kind=payload.source)."""
    return f"{item.source_kind}:{item.external_id}"
