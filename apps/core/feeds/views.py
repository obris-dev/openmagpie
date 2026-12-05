"""HTTP entry points for /v1/feeds.

`FeedListCreateView` handles POST (create) + GET (list). `FeedDetailView`
handles GET / PUT / DELETE on `/v1/feeds/<id>`; its GET is the "sort
by new and go" reader (returns the feed + its recent items, with
optional ?limit). `FeedSourcesView` + `SourceDetailView` cover the
`/sources` sub-router. The watermark seek views (`POST .../seek`) live in
`views_seek.py`.

The `/v1/feeds/<id>/...` views inherit `FeedScopedAPIView` and read
`self.feed` directly ; a missing feed raises `FeedNotFound`, DRF
converts to 404, no manual response juggling inside handlers.
"""

from __future__ import annotations

import logging

from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.response import Response

from accounts.api import AccountScopedAPIView
from common.api_params import parse_limit, wants_dry_run
from common.keyset import decode_cursor, encode_cursor
from common.pydantic_errors import pydantic_errors_to_drf
from openmagpie_schema.feed import (
    FeedItemListResponse,
    FeedListResponse,
    SourceListResponse,
    SourceOrder,
)
from telemetry import events as telemetry_events
from telemetry.constants import Surface

from .api import (
    FeedItemNotFound,
    FeedItemSvcMixin,
    FeedScopedAPIView,
    FeedSvcMixin,
    SourceNotFound,
    SourceSvcMixin,
)
from .models import FeedItem, Source
from .policy import PolicyError, validate_source_specs
from .serializers import (
    SOURCE_INPUT_LIST_ADAPTER,
    FeedCreateSerializer,
    FeedSetActiveSerializer,
    feed_item_wire,
    feed_list_item,
    feed_mutation,
    feed_view,
    source_wire,
)
from .services.sources import ConcurrentSetSourcesError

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
        feeds = self.feed_svc.list(after=after, limit=limit)
        # Page is "full" iff we got `limit` rows; if so, more pages may exist
        # and the last row's id is the cursor for the next page.
        next_cursor = str(feeds[-1].id) if len(feeds) == limit else None
        return Response(
            FeedListResponse(items=[feed_list_item(o) for o in feeds], next_cursor=next_cursor).model_dump(mode="json")
        )


class FeedDetailView(FeedScopedAPIView):
    """GET / PUT / DELETE /v1/feeds/<id>, all account-scoped. GET is the feed's
    CONFIG detail (envelope + summary + sources); the item log is a separate
    paginated route (`GET /v1/feeds/<id>/items`)."""

    def get(self, request, feed_id: str):
        # `?sources=none`: the count without the rows (the web app pages
        # sources on their own tab); the default keeps every source inline.
        with_sources = request.query_params.get(SOURCES_PARAM) != SOURCES_NONE
        return Response(
            feed_view(self.feed, with_sources=with_sources).model_dump(mode="json"),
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
        toggle has no dry-run, so the mutation/dry_run wrapper doesn't apply."""
        serializer = FeedSetActiveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.feed_svc.set_active(self.feed, is_active=serializer.validated_data["is_active"])
        return Response(feed_view(self.feed).model_dump(mode="json"), status=status.HTTP_200_OK)

    def delete(self, request, feed_id: str):
        self.feed_svc.delete(self.feed)
        return Response(status=status.HTTP_204_NO_CONTENT)


# `GET /v1/feeds/<id>?sources=none` leaves the source rows out of the detail.
SOURCES_PARAM = "sources"
SOURCES_NONE = "none"


class FeedSourcesView(SourceSvcMixin, FeedScopedAPIView):
    """Sources sub-router on `/v1/feeds/<id>/sources`.

      GET  list the feed's sources: all of them in configured order, or a
           page with `?limit=` (`?order=configured|recent`, `?after=`)
      PUT  set/replace the whole list (body = {sources: [SourceInput], dry_run?})

    Per-row DELETE lives on `SourceDetailView` so the URL keys the
    target row directly. Single-row add is intentionally absent ; the
    create-time path is the inline `sources:` block on `feed create`,
    and ongoing mutation is `feed source export -> edit -> feed source set`."""

    def get(self, request, feed_id: str):
        params = request.query_params
        # Paging is opt-in: without `limit` / `after` this is every source in
        # configured order, which `feed source export` -> `set` relies on (a
        # client that saw one page would replace the set with it).
        if "limit" not in params and "after" not in params:
            sources = self.source_svc.list(self.feed)
            return Response(SourceListResponse(items=[source_wire(s) for s in sources]).model_dump(mode="json"))
        try:
            order = SourceOrder(params.get("order") or SourceOrder.CONFIGURED)
        except ValueError:
            allowed = ", ".join(o.value for o in SourceOrder)
            return Response({"order": [f"must be one of: {allowed}"]}, status=status.HTTP_400_BAD_REQUEST)
        limit = parse_limit(request)
        raw_after = params.get("after") or None
        after = decode_cursor(raw_after) if raw_after else None
        sources = self.source_svc.page(self.feed, order=order, after=after, limit=limit)
        next_cursor = None
        if len(sources) == limit:
            edge = sources[-1]
            next_cursor = encode_cursor(edge.last_event_at if order == SourceOrder.RECENT else None, str(edge.id))
        return Response(
            SourceListResponse(
                items=[source_wire(s) for s in sources], next_cursor=next_cursor, order=order
            ).model_dump(mode="json")
        )

    def put(self, request, feed_id: str):
        # DRF happily parses a bare top-level JSON array (CLI's own
        # `_parse_set_payload` accepts that shape, so a hand-rolled
        # client easily sends it). `.get(...)` on a list raises
        # AttributeError -> 500. Reject up front with a 400 naming the
        # required shape.
        body = request.data
        if not isinstance(body, dict):
            return Response(
                {"detail": "request body must be a JSON object with a `sources` array"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            items = SOURCE_INPUT_LIST_ADAPTER.validate_python(body.get("sources") or [])
        except PydanticValidationError as exc:
            return Response({"sources": pydantic_errors_to_drf(exc)}, status=status.HTTP_400_BAD_REQUEST)
        # `dry_run` is a JSON bool. Reject anything else: `bool("false")`
        # is True (non-empty string), so a hand-rolled client sending
        # the string `"false"` would silently flip to dry-run and the
        # operator would see "would: ..." instead of the real apply.
        # Accept only a real bool (or absent, defaults to False).
        raw_dry_run = body.get("dry_run", False)
        if not isinstance(raw_dry_run, bool):
            return Response(
                {"detail": "`dry_run` must be a JSON boolean (true or false)"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        dry_run = raw_dry_run
        try:
            result = self.source_svc.set_sources(self.feed, items, dry_run=dry_run)
        except PolicyError as exc:
            # Keyed by the field it is about, the same shape feed create gives.
            return Response({"sources": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except ConcurrentSetSourcesError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(result.model_dump(mode="json"), status=status.HTTP_200_OK)


class FeedItemsView(FeedItemSvcMixin, FeedScopedAPIView):
    """GET /v1/feeds/<id>/items: the feed's item log, newest published first,
    cursor-paginated (`?after=<next_cursor>`, `?limit=`). The feed-scoped list complement to the
    by-own-id detail at /v1/feed-items/<id> ; items are read-only (no write
    verbs), so this is the only mutation-free sub-router on a feed."""

    def get(self, request, feed_id: str):
        limit = parse_limit(request)
        raw_after = request.query_params.get("after") or None
        after = decode_cursor(raw_after) if raw_after else None
        items = self.feed_item_svc.list_for_feed(self.feed, after=after, limit=limit)
        # A full page may have more behind it; the cursor is its last row's
        # sort time and id (opaque to clients).
        next_cursor = None
        if len(items) == limit:
            edge = items[-1]
            # The value the list sorted by (ITEM_SORT_AT): publish time, else ingest time.
            next_cursor = encode_cursor(edge.occurred_at or edge.created_at, str(edge.id))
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


class SourceDetailView(SourceSvcMixin, AccountScopedAPIView):
    """GET / DELETE /v1/feed-sources/<source_id>: one source by its own (globally
    unique) ULID, account-scoped ; the feed it belongs to is resolved server-side,
    not supplied by the caller. The feed-scoped set lives at /v1/feeds/<id>/sources."""

    def get(self, request, source_id: str):
        try:
            source = self.source_svc.get_by_id(source_id)
        except Source.DoesNotExist as exc:
            raise SourceNotFound(source_id) from exc
        return Response(source_wire(source).model_dump(mode="json"))

    def delete(self, request, source_id: str):
        try:
            self.source_svc.remove_by_id(source_id)
        except Source.DoesNotExist as exc:
            raise SourceNotFound(source_id) from exc
        except PolicyError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)
