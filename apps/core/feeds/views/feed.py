"""HTTP entry points for /v1/feeds.

`FeedListCreateView` handles POST (create) + GET (list). `FeedDetailView`
handles GET / PUT / PATCH / DELETE on `/v1/feeds/<id>`: GET is the feed's
config detail, PUT replaces its settings (and its sources, with
`?replace_sources=true`), PATCH pauses / resumes (a resume with
`resync_from` resyncs too). The source views live in `views/sources.py`, the
watermark seek views (`POST .../seek`) in `views/seek.py`.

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
from common.api_params import is_truthy, parse_after, parse_limit, wants_dry_run
from common.keyset import decode_cursor, encode_cursor
from common.pydantic_errors import pydantic_errors_to_drf
from openmagpie_schema.feed import (
    FeedItemListResponse,
    FeedListResponse,
)
from openmagpie_schema.feed_change import FeedChangeInput
from openmagpie_schema.feed_sources import FeedInUseResponse, FeedInUseWatch
from openmagpie_schema.text import NUL, NUL_REFUSED
from telemetry import events as telemetry_events
from telemetry.constants import Surface

from ..api import (
    FeedItemNotFound,
    FeedItemSvcMixin,
    FeedScopedAPIView,
    FeedSvcMixin,
)
from ..models import FeedItem
from ..models.feed import NAME_MAX_LENGTH
from ..operations.change import FeedChangeOperation
from ..operations.delete import FeedDeleteOperation, FeedInUseError
from ..operations.watches import FeedWatches
from ..policy import PolicyError, SourcesRefused, SourceWatermarkError, validate_source_specs
from ..serializers import (
    SOURCES_KEY,
    FeedCreateSerializer,
    feed_change,
    feed_item_wire,
    feed_list_item,
    feed_mutation,
    feed_view,
)
from ..services.sources import ConcurrentSetSourcesError

logger = logging.getLogger("feeds")


class FeedListCreateView(FeedSvcMixin, AccountScopedAPIView):
    """POST /v1/feeds (create), GET /v1/feeds (list)."""

    def post(self, request):
        serializer = FeedCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        # Here, not in the serializer: PUT shares it and checks its `sources` inside
        # `update` (only with `?replace_sources=true`).
        try:
            validate_source_specs([item.spec for item in d[SOURCES_KEY]])
        except PolicyError as exc:
            return Response({SOURCES_KEY: [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)

        if wants_dry_run(request):
            preview = self.feed_svc.build(
                user_id=str(request.user.id),
                name=d["name"],
                kind=d["kind"],
                poll_interval_seconds=d["poll_interval_seconds"],
                data=d["data"],
                is_active=d["is_active"],
            )
            # The preview has no rows, so its plan adds every source,
            # checked as `apply_set` checks them on the real create.
            try:
                plan = self.feed_svc.source_svc.plan_set(preview, d.get(SOURCES_KEY) or [])
            except PolicyError as exc:
                return Response({SOURCES_KEY: [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
            # Unsaved, so no id a watch could subscribe by: none reads it.
            preview_data = feed_mutation(preview, dry_run=True, watch_count=0).model_dump(mode="json")
            preview_data.pop("id", None)  # empty placeholder pre-save
            # The preview feed is built WITHOUT persisting Source rows, so it
            # reports zero sources. Surface the count that WOULD be created
            # (deduped, as the create keeps them) so the preview isn't a
            # misleading "(0)".
            preview_data["source_count"] = plan.result().source_count
            return Response(preview_data, status=status.HTTP_200_OK)

        try:
            feed = self.feed_svc.create(
                user_id=str(request.user.id),
                name=d["name"],
                kind=d["kind"],
                poll_interval_seconds=d["poll_interval_seconds"],
                data=d["data"],
                is_active=d["is_active"],
                sources=d.get(SOURCES_KEY) or None,
            )
        except SourcesRefused as exc:
            return Response({SOURCES_KEY: [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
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
        # No watch reads it yet: its id is minted in this request and first
        # reaches a client in this response, and a watch subscribes by id.
        return Response(
            feed_mutation(feed, dry_run=False, watch_count=0).model_dump(mode="json"),
            status=status.HTTP_201_CREATED,
        )

    def get(self, request):
        limit = parse_limit(request)
        after = parse_after(request)
        # One row past the page proves there is a next one, so a cursor is
        # only ever sent when more rows exist (never an empty last page).
        # `?q=`: names containing it (a picker's search box); absent, every feed.
        name_contains = (request.query_params.get("q") or "").strip()
        if NUL in name_contains:
            # Postgres can't query with one: refused like a NUL in a name.
            return Response({"q": [NUL_REFUSED]}, status=status.HTTP_400_BAD_REQUEST)
        if len(name_contains) > NAME_MAX_LENGTH:
            # No name is longer, so a longer search matches nothing; refused, not scanned.
            return Response({"q": [f"at most {NAME_MAX_LENGTH} characters"]}, status=status.HTTP_400_BAD_REQUEST)
        feeds = self.feed_svc.list(after=after, limit=limit + 1, name_contains=name_contains)
        has_more = len(feeds) > limit
        feeds = feeds[:limit]
        feed_ids = [str(feed.id) for feed in feeds]
        source_counts = self.feed_svc.source_svc.counts(feed_ids)
        watch_counts = FeedWatches.counts(request.account_id, feed_ids)
        next_cursor = str(feeds[-1].id) if has_more else None
        return Response(
            FeedListResponse(
                items=[
                    feed_list_item(
                        o,
                        source_count=source_counts.get(str(o.id), 0),
                        watch_count=watch_counts.get(str(o.id), 0),
                    )
                    for o in feeds
                ],
                next_cursor=next_cursor,
            ).model_dump(mode="json")
        )


# `?sources=none` on the feed detail (GET, and PATCH's answer) leaves the source
# rows out: the count without the rows (the web app pages sources on their own
# tab); the default keeps every source inline for `magpie feed get`.
SOURCES_PARAM = "sources"
SOURCES_NONE = "none"
# `?replace_sources=true` on the feed PUT: the body's `sources` replaces the
# feed's set (see FeedDetailView.put). A separate name from `sources`, which
# shapes the answer.
REPLACE_SOURCES_PARAM = "replace_sources"


def _with_sources(request) -> bool:
    return request.query_params.get(SOURCES_PARAM) != SOURCES_NONE


class FeedDetailView(FeedScopedAPIView):
    """GET / PUT / PATCH / DELETE /v1/feeds/<id>, all account-scoped. GET is
    the feed's CONFIG detail (envelope + summary + sources); the item log is a
    separate paginated route (`GET /v1/feeds/<id>/items`). PUT replaces the
    settings, and the whole source set too with `?replace_sources=true`."""

    def get(self, request, feed_id: str):
        return Response(
            feed_view(self.feed, with_sources=_with_sources(request), watch_count=self._watch_count()).model_dump(
                mode="json"
            ),
            status=status.HTTP_200_OK,
        )

    def _watch_count(self) -> int:
        """How many watches read this feed, carried by every answer about it."""
        return FeedWatches(self.feed).count()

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

        dry_run = wants_dry_run(request)
        # Replacing the sources is opt-in (`?replace_sources=true`, the web's
        # edit drawer): then `sources` replaces the feed's set in the same
        # transaction as the settings. Without it `sources` is ignored and the
        # sources are untouched: an installed CLI's `feed edit` sends
        # `"sources": []` (FeedInput's default), which must never empty a feed.
        sources = None
        if is_truthy(request.query_params.get(REPLACE_SOURCES_PARAM)):
            if not (isinstance(request.data, dict) and SOURCES_KEY in request.data):
                return Response(
                    {SOURCES_KEY: [f"send `sources` to replace with (`?{REPLACE_SOURCES_PARAM}=true`)"]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            sources = d[SOURCES_KEY]
        # Policy runs on the merged config inside build_update/update, and on
        # the added sources inside set_sources; each refusal is keyed by the
        # part it's about (the same shapes create and `PUT .../sources` use).
        try:
            updated = self.feed_svc.update(
                self.feed,
                name=d["name"],
                poll_interval_seconds=d["poll_interval_seconds"],
                data=d["data"],
                is_active=d["is_active"],
                sources=sources,
                dry_run=dry_run,
            )
        except SourcesRefused as exc:
            return Response({SOURCES_KEY: [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except PolicyError as exc:
            return Response({"data": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except ConcurrentSetSourcesError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        body = feed_mutation(updated, dry_run=dry_run, watch_count=self._watch_count())
        return Response(body.model_dump(mode="json"), status=status.HTTP_200_OK)

    def patch(self, request, feed_id: str):
        """Pause/resume (the poll pass skips inactive feeds), and with a resume,
        `resync_from`: also move every source to that time in the same
        transaction (`FeedChangeOperation`), so a refused time (400 at
        `resync_from`) leaves the feed paused; a kind with no sources is a 400
        at `detail`. Distinct from PUT, which full-replaces the config. Returns
        `FeedChangeResponse` (the detail view and `resynced_to`), NOT the
        *_mutation envelope POST/PUT use: there is no dry-run here, so one
        asked for (`?dry_run=true` or in the body) is a 400 at `detail` rather
        than a real write. Takes `?sources=none` like GET, so the web header
        gets its lean shape back."""
        # A body's dry_run is a JSON bool, read as one (`is_truthy` is for query strings).
        if wants_dry_run(request) or (isinstance(request.data, dict) and request.data.get("dry_run") is True):
            return Response(
                {"detail": "A pause or resume can't be previewed. Send it without dry_run."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # The body's one definition is the shared contract (the CLI and the
        # web build theirs from it).
        try:
            change = FeedChangeInput.model_validate(request.data)
        except PydanticValidationError as exc:
            return Response(pydantic_errors_to_drf(exc), status=status.HTTP_400_BAD_REQUEST)
        try:
            result = FeedChangeOperation(self.feed, change).run()
        except SourceWatermarkError as exc:
            return Response({"resync_from": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except PolicyError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        view = feed_view(result.feed, with_sources=_with_sources(request), watch_count=self._watch_count())
        answer = feed_change(view, resynced_to=result.resynced_to)
        return Response(answer.model_dump(mode="json"), status=status.HTTP_200_OK)

    def delete(self, request, feed_id: str):
        try:
            FeedDeleteOperation(self.feed).run()
        except FeedInUseError as exc:
            # Answered, not raised: an APIException's detail turns every value
            # into a string, and `watch_count` is a number.
            refusal = FeedInUseResponse(
                detail=str(exc),
                watch_count=exc.count,
                watches=[FeedInUseWatch(id=str(w.id), name=w.name) for w in exc.watches],
            )
            return Response(refusal.model_dump(mode="json"), status=status.HTTP_409_CONFLICT)
        except ConcurrentSetSourcesError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)


class FeedWatchesView(FeedScopedAPIView):
    """GET /v1/feeds/<id>/watches: the watches that read this feed, newest
    first, a page at a time (`?after=<next_cursor>`, `?limit=`); the same
    `WatchListResponse` the watch list answers."""

    def get(self, request, feed_id: str):
        page = FeedWatches(self.feed).page(after=parse_after(request), limit=parse_limit(request))
        return Response(page.model_dump(mode="json"), status=status.HTTP_200_OK)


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
