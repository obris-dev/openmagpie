"""HTTP entry points for a feed's sources.

`FeedSourcesView` is `/v1/feeds/<id>/sources`: list, replace the whole set
(PUT, `magpie feed source set`), add a batch (POST), remove some (DELETE).
`SourceCheckView` checks a batch before any feed exists (the new-feed page).
`SourceDetailView` is one source by its own id. Sources are added and
removed, never edited; moving one's polling position is `views_seek.py`.
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.response import Response

from accounts.api import AccountScopedAPIView
from common.api_params import parse_limit, wants_dry_run
from common.pydantic_errors import pydantic_errors_to_drf
from openmagpie_schema.feed import SourceListResponse
from openmagpie_schema.feed_sources import SOURCE_BATCH_MAX, SourceCheckResponse, SourceRemoveInput

from .api import FeedScopedAPIView, SourceNotFound, SourceSvcMixin
from .models import Source
from .policy import PolicyError
from .serializers import SOURCE_INPUT_LIST_ADAPTER, source_wire
from .services._sources_batch import InvalidSourceBatch
from .services.sources import ConcurrentSetSourcesError

# The body key a batch of sources travels under (check, add, replace).
SOURCES_KEY = "sources"


def _batch_rows(request) -> list[Any] | Response:
    """The raw rows of a `{sources: [...]}` body, each validated later on its
    own, or the 400 for a body that isn't that shape."""
    body = request.data
    rows = body.get(SOURCES_KEY) if isinstance(body, dict) else None
    if not isinstance(rows, list):
        return Response({SOURCES_KEY: ["send a `sources` array"]}, status=status.HTTP_400_BAD_REQUEST)
    if len(rows) > SOURCE_BATCH_MAX:
        return Response(
            {SOURCES_KEY: [f"at most {SOURCE_BATCH_MAX} sources at a time"]}, status=status.HTTP_400_BAD_REQUEST
        )
    return rows


class SourceCheckView(SourceSvcMixin, AccountScopedAPIView):
    """POST /v1/feed-sources/check: what adding these sources would do, row by
    row, before any feed exists (the new-feed page). Changes nothing."""

    def post(self, request):
        rows = _batch_rows(request)
        if isinstance(rows, Response):
            return rows
        checked, _new = self.source_svc.check(None, rows)
        return Response(SourceCheckResponse(rows=checked).model_dump(mode="json"))


class FeedSourcesView(SourceSvcMixin, FeedScopedAPIView):
    """Sources sub-router on `/v1/feeds/<id>/sources`.

      GET     the feed's sources in configured order: all of them, or a page
              with `?limit=` (and `?after=<last id>`)
      PUT     replace the whole set (body = {sources: [SourceInput], dry_run?})
      POST    add a batch (body = {sources: [...]}, `?dry_run=true` previews):
              new rows are added, ones already on the feed skipped, and any
              invalid row refuses the batch (400 with every row's verdict)
      DELETE  remove some (body = {ids: [...]})

    One source's detail / delete lives on `SourceDetailView`."""

    def get(self, request, feed_id: str):
        params = request.query_params
        # Paging is opt-in: without `limit` / `after` this is every source in
        # configured order, which `feed source export` -> `set` relies on (a
        # client that saw one page would replace the set with it).
        if "limit" not in params and "after" not in params:
            sources = self.source_svc.list(self.feed)
            return Response(SourceListResponse(items=[source_wire(s) for s in sources]).model_dump(mode="json"))
        limit = parse_limit(request)
        # One row past the page proves there is a next one (see the feed list).
        sources = self.source_svc.page(self.feed, after=params.get("after") or None, limit=limit + 1)
        has_more = len(sources) > limit
        sources = sources[:limit]
        next_cursor = str(sources[-1].id) if has_more else None
        return Response(
            SourceListResponse(items=[source_wire(s) for s in sources], next_cursor=next_cursor).model_dump(mode="json")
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
            items = SOURCE_INPUT_LIST_ADAPTER.validate_python(body.get(SOURCES_KEY) or [])
        except PydanticValidationError as exc:
            return Response({SOURCES_KEY: pydantic_errors_to_drf(exc)}, status=status.HTTP_400_BAD_REQUEST)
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
        try:
            result = self.source_svc.set_sources(self.feed, items, dry_run=raw_dry_run)
        except PolicyError as exc:
            # Keyed by the field it is about, the same shape feed create gives.
            return Response({SOURCES_KEY: [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        except ConcurrentSetSourcesError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(result.model_dump(mode="json"), status=status.HTTP_200_OK)

    def post(self, request, feed_id: str):
        rows = _batch_rows(request)
        if isinstance(rows, Response):
            return rows
        dry_run = wants_dry_run(request)
        try:
            result = self.source_svc.add(self.feed, rows, dry_run=dry_run)
        except InvalidSourceBatch as exc:
            body = SourceCheckResponse(rows=exc.rows).model_dump(mode="json")
            return Response({"detail": str(exc), **body}, status=status.HTTP_400_BAD_REQUEST)
        except PolicyError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except ConcurrentSetSourcesError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        created = status.HTTP_200_OK if dry_run else status.HTTP_201_CREATED
        return Response(result.model_dump(mode="json"), status=created)

    def delete(self, request, feed_id: str):
        try:
            body = SourceRemoveInput.model_validate(request.data)
        except PydanticValidationError as exc:
            return Response(pydantic_errors_to_drf(exc), status=status.HTTP_400_BAD_REQUEST)
        try:
            result = self.source_svc.remove_many(self.feed, body.ids)
        except PolicyError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except ConcurrentSetSourcesError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(result.model_dump(mode="json"))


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
        except ConcurrentSetSourcesError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)
