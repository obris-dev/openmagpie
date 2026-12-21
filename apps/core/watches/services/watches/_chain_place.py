"""Where a step is in a watch's chain: the watch's own step of a kind by id
(`StepLookupMixin.find_watch_step`), where a new one goes (`insert_place`),
and whether the chain has room for it (`refuse_full`); and the account's
steps by id (`get_many`) and their kinds in use (`kinds_in_use`)."""

from __future__ import annotations

from collections.abc import Iterable

from common.fields import is_valid_ulid
from openmagpie_schema.watch import PATH_MAX_ACTIONS
from watches.models import Watch, WatchAction

from ._chain_errors import ChainFullError


def insert_place(length: int, rank: int | None) -> int:
    """Where a new step goes in a chain of `length`: at `rank`, else last."""
    return length if rank is None else max(0, min(rank, length))


def refuse_full(length: int) -> None:
    """`ChainFullError` when a chain of `length` can't take another step."""
    if length >= PATH_MAX_ACTIONS:
        raise ChainFullError()


class StepLookupMixin:
    """For an account-scoped service: a watch's own step by id, and steps by
    id across the account."""

    account_id: str

    def get_many(self, ids: Iterable[str], /) -> dict[str, WatchAction]:
        """The account's steps among `ids`, by id; one query. A step that's
        gone (or another account's) is absent."""
        wanted = set(ids)
        if not wanted:
            return {}
        return {str(step.id): step for step in WatchAction.objects.filter(account_id=self.account_id, id__in=wanted)}

    def kinds_in_use(self) -> frozenset[str]:
        """The kinds of the account's steps: one query over its steps, a few
        per watch (at most PATH_MAX_ACTIONS each)."""
        kinds = WatchAction.objects.filter(account_id=self.account_id).values_list("kind", flat=True).distinct()
        return frozenset(str(kind) for kind in kinds)

    def find_watch_step(self, watch: Watch, kind: str, step_id: str) -> WatchAction | None:
        """`watch`'s `kind` step `step_id` on its first path, or None (an id
        that isn't one, or a step of another account, path or kind)."""
        if not is_valid_ulid(step_id):
            return None
        return WatchAction.objects.filter(
            id=step_id, account_id=self.account_id, path_id=watch.initial_path_id, kind=kind
        ).first()
