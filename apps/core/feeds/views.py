"""HTTP entry points for /v1/feeds.

`FeedListCreateView` handles POST (create) + GET (list). `FeedDetailView`
handles GET / PUT / DELETE on `/v1/feeds/<id>`; its GET is the "sort
by new and go" reader (returns the feed + its recent items, with
optional ?limit). The source views live in `views_sources.py`, the
watermark seek views (`POST .../seek`) in `views_seek.py`.

The `/v1/feeds/<id>/...` views inherit `FeedScopedAPIView` and read
`self.feed` directly ; a missing feed raises `FeedNotFound`, DRF
converts to 404, no manual response juggling inside handlers.
"""

from __future__ import annotations

import logging

from rest_framework import status
from rest_framework.response import Response

from accounts.api import AccountScopedAPIView
from common.api_params import parse_limit, wants_dry_run
from common.keyset import decode_cursor, encode_cursor
from openmagpie_schema.feed import (
    FeedItemListResponse,
    FeedListResponse,
)
from openmagpie_schema.feed_sources import FeedInUseWatch
from telemetry import events as telemetry_events
from telemetry.constants import Surface

from .api import (
    FeedInUse,
    FeedItemNotFound,
    FeedItemSvcMixin,
    FeedScopedAPIView,
    FeedSvcMixin,
)
from .models import FeedItem
from .operations.delete import FeedDeleteOperation, FeedInUseError
from .policy import PolicyError, validate_source_specs
from .serializers import (
    FeedCreateSerializer,
    FeedSetActiveSerializer,
    feed_item_wire,
    feed_list_item,
    feed_mutation,
    feed_view,
)

logger = logging.getLogger("feeds")


class FeedListCreateView(FeedSvcMixin, AccountScopedAPIView):
    """POST /v1/feeds (create), GET /v1/feeds (list)."""

    def post(self, request):
        serializer = FeedCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        # Here, not in the serializer: PUT shares it and ignores `sources`.
        try:
            validate_source_specs([item.spec for item in d["sources"]])
        except PolicyError as exc:
            return Response({"sources": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)

        if wants_dry_run(request):
            preview = self.feed_svc.build(
                user_id=str(request.user.id),
                name=d["name"],
                kind=d["kind"],
                poll_interval_seconds=d["poll_interval_seconds"],
                data=d["data"],
                is_active=d["is_active"],
            )
            preview_data = feed_mutation(preview, dry_run=True).model_dump(mode="json")
            preview_data.pop("id", None)  # empty placeholder pre-save
            # The preview feed is built WITHOUT persisting Source rows, so it
            # reports zero sources. Surface the count that WOULD be created
            # from the (already-validated) request so the preview isn't a
            # misleading "(0)".
            preview_data["source_count"] = len(d.get("sources") or [])
            return Response(preview_data, status=status.HTTP_200_OK)

        feed = self.feed_svc.create(
            user_id=str(request.user.id),
            name=d["name"],
            kind=d["kind"],
            poll_interval_seconds=d["poll_interval_seconds"],
            data=d["data"],
            is_active=d["is_active"],
            sources=d.get("sources") or None,
        )
        # Anonymous telemetry (no-op only when opted out). Emitted from this API seam,
        # not the service layer, so the canned quickstart seed (which creates feeds
        # via the service) isn't counted as a user-created feed -- quickstart_completed
        # covers the install. Guarded so a telemetry hiccup never fails the create.
        with telemetry_events.guard():
            if telemetry_events.enabled():  # gather only when emitting (skips the Source query when off)
                kinds = [s.kind for s in self.feed_svc.source_svc.list(feed)]
                telemetry_events.feed_created(
                    source_count=len(kinds),
                    connector_kinds=kinds,
                    surface=getattr(request, "surface", Surface.API.value),
                )
        return Response(
            feed_mutation(feed, dry_run=False).model_dump(mode="json"),
            status=status.HTTP_201_CREATED,
        )

    def get(self, request):
        limit = parse_limit(request)
        after = request.query_params.get("after") or None
        # One row past the page proves there is a next one, so a cursor is
        # only ever sent when more rows exist (never an empty last page).
        feeds = self.feed_svc.list(after=after, limit=limit + 1)
        has_more = len(feeds) > limit
        feeds = feeds[:limit]
        source_counts = self.feed_svc.source_svc.counts(feeds)
        next_cursor = str(feeds[-1].id) if has_more else None
        return Response(
            FeedListResponse(
                items=[feed_list_item(o, source_count=source_counts.get(str(o.id), 0)) for o in feeds],
                next_cursor=next_cursor,
            ).model_dump(mode="json")
        )


# `?sources=none` on the feed detail (GET, and PATCH's answer) leaves the source
# rows out: the count without the rows (the web app pages sources on their own
# tab); the default keeps every source inline for `magpie feed get`.
SOURCES_PARAM = "sources"
SOURCES_NONE = "none"


def _with_sources(request) -> bool:
    return request.query_params.get(SOURCES_PARAM) != SOURCES_NONE


class FeedDetailView(FeedScopedAPIView):
    """GET / PUT / DELETE /v1/feeds/<id>, all account-scoped. GET is the feed's
    CONFIG detail (envelope + summary + sources); the item log is a separate
    paginated route (`GET /v1/feeds/<id>/items`)."""

    def get(self, request, feed_id: str):
        return Response(
            feed_view(self.feed, with_sources=_with_sources(request)).model_dump(mode="json"),
            status=status.HTTP_200_OK,
        )

    def put(self, request, feed_id: str):
        serializer = FeedCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        if d["kind"] != self.feed.kind:
            return Response(
                {
                    "error": "kind_immutable",
                    "detail": f"feed kind is {self.feed.kind!r} and cannot be changed (requested {d['kind']!r})",
                },
                status=status.HTTP_409_CONFLICT,
            )

        edit_kwargs = {
            "name": d["name"],
            "poll_interval_seconds": d["poll_interval_seconds"],
            "data": d["data"],
            "is_active": d["is_active"],
        }
        # Policy runs on the merged config inside build_update/update;
        # map PolicyError -> 400 (same shape create uses).
        try:
            if wants_dry_run(request):
                preview = self.feed_svc.build_update(self.feed, **edit_kwargs)
                return Response(
                    feed_mutation(preview, dry_run=True).model_dump(mode="json"),
                    status=status.HTTP_200_OK,
                )
            updated = self.feed_svc.update(self.feed, **edit_kwargs)
            return Response(
                feed_mutation(updated, dry_run=False).model_dump(mode="json"),
                status=status.HTTP_200_OK,
            )
        except PolicyError as exc:
            return Response({"data": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)

    def patch(self, request, feed_id: str):
        """Pause/resume: flip is_active only (the poll pass skips inactive feeds).
        Distinct from PUT, which full-replaces the config. Deliberately returns the
        detail view (feed_view), NOT the *_mutation envelope POST/PUT use: a one-bit
        toggle has no dry-run, so the mutation/dry_run wrapper doesn't apply.
        Takes `?sources=none` like GET, so the web header gets its lean shape back."""
        serializer = FeedSetActiveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.feed_svc.set_active(self.feed, is_active=serializer.validated_data["is_active"])
        return Response(
            feed_view(self.feed, with_sources=_with_sources(request)).model_dump(mode="json"),
            status=status.HTTP_200_OK,
        )

    def delete(self, request, feed_id: str):
        try:
            FeedDeleteOperation(self.feed).run()
        except FeedInUseError as exc:
            watches = [FeedInUseWatch(id=str(w.id), name=w.name).model_dump() for w in exc.watches]
            raise FeedInUse(str(exc), watches) from exc
        return Response(status=status.HTTP_204_NO_CONTENT)


class FeedItemsView(FeedItemSvcMixin, FeedScopedAPIView):
    """GET /v1/feeds/<id>/items: the feed's item log, newest published first,
    cursor-paginated (`?after=<next_cursor>`, `?limit=`). The feed-scoped list complement to the
    by-own-id detail at /v1/feed-items/<id> ; items are read-only (no write
    verbs), so this is the only mutation-free sub-router on a feed."""

    def get(self, request, feed_id: str):
        limit = parse_limit(request)
        raw_after = request.query_params.get("after") or None
        after = decode_cursor(raw_after) if raw_after else None
        # One row past the page proves there is a next one (see the feed list);
        # the cursor is the last shown row's time and id (opaque to clients).
        items = self.feed_item_svc.list_for_feed(self.feed, after=after, limit=limit + 1)
        has_more = len(items) > limit
        items = items[:limit]
        next_cursor = encode_cursor(items[-1].occurred_at, str(items[-1].id)) if has_more else None
        return Response(
            FeedItemListResponse(items=[feed_item_wire(i) for i in items], next_cursor=next_cursor).model_dump(
                mode="json"
            )
        )


class FeedItemDetailView(FeedItemSvcMixin, AccountScopedAPIView):
    """GET /v1/feed-items/<item_id>: one feed item by its own (globally unique)
    ULID, account-scoped. A feed item is a dependent record of its feed, so it is
    parent-qualified ; the list (lean rows) lives nested at /v1/feeds/<id>/items.
    Read-only."""

    def get(self, request, item_id: str):
        try:
            item = self.feed_item_svc.get(item_id)
        except FeedItem.DoesNotExist as exc:
            raise FeedItemNotFound(item_id) from exc
        return Response(feed_item_wire(item).model_dump(mode="json"))
