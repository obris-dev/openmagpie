"""Paging a feed's sources (`SourceService.page`): split from sources.py,
which owns the set's lifecycle, the way seek lives in _sources_seek.py."""

from __future__ import annotations

import builtins
from typing import TYPE_CHECKING

from django.db.models import QuerySet

from feeds.models import Feed, Source


class SourcePageMixin:
    """Mixed into `SourceService`, which provides `self.account_id` and the
    helpers stubbed under TYPE_CHECKING below (checker-only declarations; at
    runtime the MRO resolves them to the service's real methods)."""

    account_id: str

    if TYPE_CHECKING:

        def _scoped(self, feed: Feed) -> QuerySet[Source]: ...
        def _assert_scope(self, account_id: str, what: str) -> None: ...

    def page(self, feed: Feed, *, after: str | None = None, limit: int = 50) -> builtins.list[Source]:
        """One page of a feed's sources in configured order (by id, on the
        (account_id, feed_id, id) index); `after` is the previous page's last
        source id."""
        self._assert_scope(str(feed.account_id), "feed")
        qs = self._scoped(feed)
        if after:
            qs = qs.filter(id__gt=after)
        return builtins.list(qs.order_by("id")[:limit])
