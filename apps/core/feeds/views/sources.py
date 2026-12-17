"""HTTP entry points for a feed's sources.

`FeedSourcesView` is `/v1/feeds/<id>/sources`: list, replace the whole set
(PUT, `magpie feed source set`), remove some (DELETE). (The web app saves a
feed's settings and sources together, `PUT /v1/feeds/<id>`.)
`SourceCheckView` checks a batch row by row before it is saved.
`SourceDetailView` is one source by its own id. Sources are added and
removed, never edited; resyncing from a time is `views/seek.py`.
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.response import Response

from accounts.api import AccountScopedAPIView
from common.api_params import parse_after, parse_limit
from common.pydantic_errors import ROOT_KEY, pydantic_errors_to_drf
from openmagpie_schema.feed import SourceListResponse
from openmagpie_schema.feed_sources import SOURCE_BATCH_MAX, SourceCheckResponse, SourceRemoveInput

from ..api import FeedScopedAPIView, SourceNotFound, SourceSvcMixin
from ..models import Source
from ..policy import PolicyError
from ..serializers import SOURCE_INPUT_LIST_ADAPTER, SOURCES_KEY, source_wire
from ..services.sources import ConcurrentSetSourcesError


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
    """POST /v1/feed-sources/check: what saving these sources would do, row by
    row (the feed drawer checks each new source as it's typed). Changes
    nothing."""

    def post(self, request):
        rows = _batch_rows(request)
        if isinstance(rows, Response):
            return rows
        checked = self.source_svc.check(rows)
        return Response(SourceCheckResponse(rows=checked).model_dump(mode="json"))


class FeedSourcesView(SourceSvcMixin, FeedScopedAPIView):
    """Sources sub-router on `/v1/feeds/<id>/sources`.

      GET     the feed's sources in configured order: all of them, or a page
              with `?limit=` (and `?after=<last id>`)
      PUT     replace the whole set (body = {sources: [SourceInput], dry_run?})
      DELETE  remove some (body = {ids: [...]}) or all (body = {all: true})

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
        sources = self.source_svc.page(self.feed, after=parse_after(request), limit=limit + 1)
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

    def delete(self, request, feed_id: str):
        try:
            body = SourceRemoveInput.model_validate(request.data)
        except PydanticValidationError as exc:
            errors = pydantic_errors_to_drf(exc)
            # A whole-body refusal (`ids` or `all`) reads as `detail`, like
            # this view's other refusals.
            if ROOT_KEY in errors:
                errors["detail"] = " ".join(errors.pop(ROOT_KEY))
            return Response(errors, status=status.HTTP_400_BAD_REQUEST)
        try:
            result = self.source_svc.remove_many(self.feed, None if body.all else body.ids)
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
