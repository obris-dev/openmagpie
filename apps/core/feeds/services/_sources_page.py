"""Paging a feed's sources (`SourceService.page`): split from sources.py,
which owns the set's lifecycle, the way seek lives in _sources_seek.py."""

from __future__ import annotations

import builtins
from typing import TYPE_CHECKING

from django.db.models import F, Q, QuerySet

from common.keyset import Cursor, InvalidCursor, LegacyId
from feeds.models import Feed, Source
from openmagpie_schema.feed import SourceOrder


class SourcePageMixin:
    """Mixed into `SourceService`, which provides `self.account_id` and the
    helpers stubbed under TYPE_CHECKING below (checker-only declarations; at
    runtime the MRO resolves them to the service's real methods)."""

    account_id: str

    if TYPE_CHECKING:

        def _scoped(self, feed: Feed) -> QuerySet[Source]: ...
        def _assert_scope(self, account_id: str, what: str) -> None: ...

    def page(
        self,
        feed: Feed,
        *,
        order: SourceOrder,
        after: Cursor | LegacyId | None = None,
        limit: int = 50,
    ) -> builtins.list[Source]:
        """One page of a feed's sources. CONFIGURED is the order they were
        added (by id); RECENT is newest post first, never-posted last, ties by
        id, answered from the (account_id, feed_id, last_event_at, id) index.
        `after` continues from the previous page's last source; a bare id
        continues from that source's own position."""
        self._assert_scope(str(feed.account_id), "feed")
        qs = self._scoped(feed)
        if order == SourceOrder.CONFIGURED:
            if after is not None:
                qs = qs.filter(id__gt=after.id)
            return builtins.list(qs.order_by("id")[:limit])
        if isinstance(after, LegacyId):
            edge = qs.filter(id=after.id).values_list("last_event_at", flat=True)
            if not edge.exists():
                raise InvalidCursor()
            after = Cursor(at=edge.first(), id=after.id)
        if after is not None:
            if after.at is None:
                # Past the edge into the never-posted tail: only that tail remains.
                qs = qs.filter(last_event_at__isnull=True, id__lt=after.id)
            else:
                qs = qs.filter(
                    Q(last_event_at__lt=after.at)
                    | Q(last_event_at=after.at, id__lt=after.id)
                    | Q(last_event_at__isnull=True)
                )
        return builtins.list(qs.order_by(F("last_event_at").desc(nulls_last=True), "-id")[:limit])
