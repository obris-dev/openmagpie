"""Moving one step to another place in its watch's chain
(`ChainMoveMixin.move`): the chain renumbered, every step's settings, id and
runs kept. A move never takes a step above a step whose values it takes, or
below a step that takes its values (`check_move`)."""

from __future__ import annotations

import builtins
from typing import TYPE_CHECKING

from django.db import transaction

from common.locks import path_chain_lock
from watches.models import WatchAction

from ._chain_errors import ConcurrentChainError, MoveRankError, StepMovedError
from ._step_input_checks import chain_steps, check_move


class ChainMoveMixin:
    """For the chain service: `move`. Reads the chain and renumbers it with
    the service's own `list_for_path` and `_renumber`."""

    account_id: str

    if TYPE_CHECKING:  # the chain service's own, which it brings

        def list_for_path(self, path_id: str, /) -> builtins.list[WatchAction]: ...

        def _renumber(self, ordered: builtins.list[WatchAction]) -> None: ...

    def move(
        self, action: WatchAction, /, *, rank: int, from_rank: int | None = None, dry_run: bool = False
    ) -> WatchAction:
        """Move `action` to `rank` (its place once moved, 0-based) in its
        chain; the steps between shift by one. A move to its own place changes
        nothing. Refuses a rank past the last step (MoveRankError), a step no
        longer at `from_rank` when that's given (StepMovedError), and an order
        that breaks a step's values (StepOrderError). Raises
        `ConcurrentChainError` when another chain change holds the path's
        lock. With `dry_run`, checks it and returns the row at the rank it
        would take, saving nothing and taking no lock. Digest windows and runs
        are keyed by the step's id, so they stay with it. Posts already partway
        through go on along the chain as it stands after the move: the drain
        hands a post to the step after the one it just ran, by that step's
        place when it finishes (`next_in_chain`), so a post waiting at the moved
        step goes on from its new place, and the steps now above it don't run
        for it."""
        if str(action.account_id) != self.account_id:
            raise ValueError(f"action account_id mismatch: {action.account_id!r} not in scope {self.account_id!r}")
        path_id = str(action.path_id)
        if dry_run:
            return self._moved(self.list_for_path(path_id), action, rank, from_rank, save=False)
        with path_chain_lock(path_id) as acquired:
            if not acquired:
                raise ConcurrentChainError()
            with transaction.atomic():
                return self._moved(self.list_for_path(path_id), action, rank, from_rank, save=True)

    def _moved(
        self, chain: builtins.list[WatchAction], action: WatchAction, rank: int, from_rank: int | None, *, save: bool
    ) -> WatchAction:
        """`action` checked into `rank` of `chain` (as read now), renumbered
        when `save`; the row as it stands after."""
        action_id = str(action.id)
        at = next((i for i, row in enumerate(chain) if str(row.id) == action_id), None)
        if at is None:
            raise WatchAction.DoesNotExist(action_id)  # removed meanwhile: the view's 404
        if from_rank is not None and from_rank != at:
            raise StepMovedError()
        if rank >= len(chain):
            raise MoveRankError(len(chain) - 1)
        row = chain[at]
        if rank == at:
            return row
        check_move(chain_steps(chain), at, rank)
        order = [one for one in chain if str(one.id) != action_id]
        order.insert(rank, row)
        if save:
            self._renumber(order)
        else:
            row.rank = rank
        return row
