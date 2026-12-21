"""WatchLookupMixin: the account's watches by id, and whether it has any.

Split out of `WatchService` (`_service.py`) so it stays under the 350-line
cap; account-scoped like its host (reads `self.account_id`)."""

from __future__ import annotations

from collections.abc import Iterable

from watches.models import Watch


class WatchLookupMixin:
    """Mixed into WatchService, which provides `self.account_id`."""

    account_id: str

    def has_watches(self, *, live: bool = False) -> bool:
        """Whether the account has a watch (`live`: one that's on); one query
        that stops at the first row."""
        watches = Watch.objects.filter(account_id=self.account_id)
        return (watches.filter(is_active=True) if live else watches).exists()

    def get_many(self, ids: Iterable[str], /) -> dict[str, Watch]:
        """The account's watches among `ids`, by id; one query. A watch that's
        gone (or another account's) is absent."""
        wanted = set(ids)
        if not wanted:
            return {}
        return {str(watch.id): watch for watch in Watch.objects.filter(account_id=self.account_id, id__in=wanted)}
