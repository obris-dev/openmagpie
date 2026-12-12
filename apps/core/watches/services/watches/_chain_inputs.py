"""What a whole-chain save makes of each submitted step: the existing row its
`id` names, and whether it still carries a masked secret. Split from
`_actions.py` (the chain service) to keep it under the length cap."""

from __future__ import annotations

from pydantic import ValidationError

from openmagpie_schema.watch import WatchActionInput
from watches.models import WatchAction
from watches.policy import PolicyError
from watches.registry import parse_config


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


def submitted_has_masked_secret(spec: WatchActionInput) -> bool:
    """Whether a submitted action arrives with a still-masked secret.
    Parses shape-only (no policy). An unknown kind (KeyError) or invalid
    shape (ValidationError) returns False so the REAL error surfaces from
    `merge_config` right after, not as a confusing guard failure ; any
    other exception is a genuine bug and propagates."""
    try:
        return parse_config(spec.kind, spec.config.model_dump(mode="json")).has_masked_secret()
    except (KeyError, ValidationError):
        return False
