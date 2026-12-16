"""What a whole-chain save makes of each submitted step: the existing row its
`id` names (a masked secret on a new one is refused by `merge_config`).
Split from `_actions.py` (the chain service) to keep it under the length
cap."""

from __future__ import annotations

from watches.models import WatchAction
from watches.policy import PolicyError


def resolve_prior(sid: str, existing: dict[str, WatchAction], kept_ids: set[str]) -> WatchAction | None:
    """The existing row a submitted `id` refers to, or None for a new
    action (empty id). Raises PolicyError on an id that isn't on this
    path (stale / cross-path) or one submitted twice."""
    if not sid:
        return None
    if sid not in existing:
        raise PolicyError(f"action {sid!r} is not on this watch; omit `id` to add a new action")
    if sid in kept_ids:
        raise PolicyError(f"action {sid!r} appears more than once in the chain")
    return existing[sid]
