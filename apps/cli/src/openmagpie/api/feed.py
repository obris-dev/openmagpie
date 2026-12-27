"""Feeds API resource client.

Wraps the `/v1/feeds` endpoints. Both the response models and the `FeedInput`
request envelope live ONCE in the shared `openmagpie_schema.feed` package
(mirroring `WatchInput`); this module imports them verbatim and adds the
resource client.
"""

from __future__ import annotations

import builtins
from typing import Any

from openmagpie_schema.feed import (
    FeedInput,
    FeedItemListResponse,
    FeedItemWire,
    FeedListResponse,
    FeedMutationResponse,
    FeedView,
    FeedWire,
    SourceListResponse,
    SourceSeekResult,
    SourceSetResult,
    SourceWire,
)

from .. import routes
from ..http import MagpieClient

# Sources per request when reading a feed's whole source list: the server's
# page-size cap (`MAX_LIMIT` in apps/core/common/api_params.py); asking for
# more is clamped to it.
SOURCES_PAGE_SIZE = 1000

__all__ = [
    "FeedApi",
    "FeedInput",
    "FeedItemListResponse",
    "FeedItemWire",
    "FeedListResponse",
    "FeedMutationResponse",
    "FeedView",
    "FeedWire",
    "SourceSeekResult",
    "SourceSetResult",
    "SourceWire",
]


class FeedApi:
    """Resource client for `/v1/feeds`."""

    def __init__(self, http: MagpieClient) -> None:
        self._http = http

    def create(self, body: dict[str, Any], *, dry_run: bool = False) -> FeedMutationResponse:
        params = {"dry_run": "true"} if dry_run else None
        raw = self._http.post(routes.feeds.collection, json_body=body, params=params)
        return FeedMutationResponse.model_validate(raw)

    def list(self, *, after: str | None = None, limit: int | None = None) -> FeedListResponse:
        """One page of feeds (cursor-paginated, newest-first by ULID pk).
        `after` = id of the last feed from the previous page; omit on first
        call. The returned `next_cursor` is None when there are no more rows.
        """
        params: dict[str, Any] = {}
        if after:
            params["after"] = after
        if limit is not None:
            params["limit"] = limit
        raw = self._http.get(routes.feeds.collection, params=params or None)
        return FeedListResponse.model_validate(raw)

    def get(self, feed_id: str) -> FeedView:
        """GET one feed's CONFIG detail (account-scoped): the kind-independent
        envelope + display `summary` + its current source set. The item log is a
        separate read (`feed item list` / GET /v1/feeds/<id>/items); this view is
        the feed's configuration, not its items."""
        raw = self._http.get(routes.feeds.detail(feed_id))
        return FeedView.model_validate(raw)

    def update(self, feed_id: str, body: dict[str, Any], *, dry_run: bool = False) -> FeedMutationResponse:
        params = {"dry_run": "true"} if dry_run else None
        raw = self._http.put(routes.feeds.detail(feed_id), json_body=body, params=params)
        return FeedMutationResponse.model_validate(raw)

    def set_active(self, feed_id: str, *, is_active: bool) -> FeedView:
        """PATCH the active flag only (pause/resume): the server stops/starts polling
        this feed's sources. No config replace, unlike update()."""
        raw = self._http.patch(routes.feeds.detail(feed_id), json_body={"is_active": is_active})
        return FeedView.model_validate(raw)

    def delete(self, feed_id: str) -> None:
        self._http.delete(routes.feeds.detail(feed_id))

    # ── Items sub-resource (read-only) ─────────────────────────────────

    def list_items(self, feed_id: str, *, after: str | None = None, limit: int | None = None) -> FeedItemListResponse:
        """One page of the feed's items, newest published first. `after` is the
        previous page's `next_cursor` (opaque: pass it back as-is); the returned
        `next_cursor` is None when there are no more rows."""
        params: dict[str, Any] = {}
        if after:
            params["after"] = after
        if limit is not None:
            params["limit"] = limit
        raw = self._http.get(routes.feeds.items(feed_id), params=params or None)
        return FeedItemListResponse.model_validate(raw)

    def get_item(self, item_id: str) -> FeedItemWire:
        """GET one feed item by its own (globally unique) ULID, account-scoped."""
        raw = self._http.get(routes.feed_items.detail(item_id))
        return FeedItemWire.model_validate(raw)

    # ── Sources sub-resource ───────────────────────────────────────────

    def list_sources(self, feed_id: str) -> builtins.list[SourceWire]:
        """Every source on the feed, in configured order, read a page at a
        time. Always the WHOLE list: `feed source export` -> `set` replaces the
        set with what it read, so stopping at one page would drop the rest."""
        sources: list[SourceWire] = []
        after: str | None = None
        while True:
            params: dict[str, Any] = {"limit": SOURCES_PAGE_SIZE}
            if after:
                params["after"] = after
            page = SourceListResponse.model_validate(self._http.get(routes.feeds.sources(feed_id), params=params))
            sources.extend(page.items)
            if not page.next_cursor:
                return sources
            after = page.next_cursor

    def get_source(self, source_id: str) -> SourceWire:
        """GET one source by its own (globally unique) ULID; the server resolves
        its feed (sources address by own id, not feed-scoped)."""
        raw = self._http.get(routes.feed_sources.detail(source_id))
        return SourceWire.model_validate(raw)

    def set_sources(
        self,
        feed_id: str,
        sources: builtins.list[dict[str, Any]],
        *,
        dry_run: bool = False,
    ) -> SourceSetResult:
        raw = self._http.put(
            routes.feeds.sources(feed_id),
            json_body={"sources": sources, "dry_run": dry_run},
        )
        return SourceSetResult.model_validate(raw)

    def seek_sources(self, feed_id: str, *, to: str, dry_run: bool, resume: bool = False) -> SourceSeekResult:
        """Move EVERY source watermark on the feed to `to` (a RAW window value the
        server resolves on its clock: a keyword like `now`, a duration, or ISO;
        required, no default). `dry_run` previews the per-direction tally without
        writing. `resume` resumes a paused feed in the same write (never with
        `dry_run`); it's sent only when set."""
        body: dict[str, object] = {"to": to, "dry_run": dry_run}
        if resume:
            body["resume"] = True
        raw = self._http.post(routes.feeds.sources_seek(feed_id), json_body=body)
        return SourceSeekResult.model_validate(raw)

    def seek_source(self, source_id: str, *, to: str, dry_run: bool) -> SourceSeekResult:
        """`seek_sources` for ONE source by its own id (the server resolves its feed)."""
        raw = self._http.post(routes.feed_sources.seek(source_id), json_body={"to": to, "dry_run": dry_run})
        return SourceSeekResult.model_validate(raw)

    def delete_source(self, source_id: str) -> None:
        # By the source's own id; the server resolves its feed (sources address
        # by own id now, not feed-scoped).
        self._http.delete(routes.feed_sources.detail(source_id))
