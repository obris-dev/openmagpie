"""One step's wire shape, for every read and preview of a step: its typed
config redacted, its summary, and the resource it points at (the saved
webhook or signal it sends to, the LLM connection it runs on, the Slack
connection it posts through) by name.
Split from `serializers/watch.py`
(the watch's own shapes) to keep each under the length cap; that module
builds a watch's chain from these."""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from openmagpie_schema.watch import (
    WatchActionInput,
    WatchActionMutationResponse,
    WatchActionWire,
    build_watch_action_wire,
)
from openmagpie_schema.watch_actions import ActionResource, WatchActionConfigSummary
from watches.models import WatchAction
from watches.registry import known_kinds, load_config, validate_config
from watches.services import WatchActionService

logger = logging.getLogger("watches")

_EMPTY_SUMMARY = WatchActionConfigSummary()


def resource_names_of(actions: Sequence[WatchAction]) -> dict[ActionResource, str]:
    """The names of the resources these steps (one account's chain) send
    to, one query per kind that's there, for `watch_action_wire`'s `names`."""
    resources = [resource for action in actions if (resource := action.known_resource)]
    if not resources:
        return {}
    return WatchActionService(account_id=str(actions[0].account_id)).resource_names(resources)


def _action_summary(action: WatchAction) -> WatchActionConfigSummary:
    """Display projection from the typed config; per-row fail-safe so one
    corrupt blob never 500s a list. The set is what `load_config` +
    `summary` can raise on a bad at-rest row: KeyError (kind no longer
    registered), PydanticValidationError (stored shape drift),
    NotImplementedError (a kind missing its summary contract), ValueError
    (a degenerate stored value, e.g. an out-of-range URL port)."""
    try:
        return load_config(action).summary()
    except (KeyError, PydanticValidationError, NotImplementedError, ValueError):
        ref = "preview" if _is_unsaved(action) else action.id  # unsaved preview row has no real id to log
        logger.exception("action %s config failed summary (kind=%s)", ref, action.kind)
        return _EMPTY_SUMMARY


def _action_redacted(action: WatchAction) -> dict[str, Any] | None:
    """`action.config` through the typed config's redacted_dump; fail-safe to None
    (a corrupt at-rest config the wire renders as `config: null`) rather than 500
    a `many` list. None (not a sentinel dict) because the wire config is now a
    typed union: a `{"error": ...}` dict can't validate as 3 of the 4 kinds
    (required fields), so it would re-raise; None is the member's degrade. Same
    catch set as `_action_summary`."""
    try:
        return load_config(action).redacted_dump()
    except (KeyError, PydanticValidationError, NotImplementedError, ValueError):
        ref = "preview" if _is_unsaved(action) else action.id  # unsaved preview row has no real id to log
        logger.exception("action %s config failed redaction (kind=%s)", ref, action.kind)
        return None


def _is_unsaved(action: WatchAction) -> bool:
    """Django's flag for an in-memory row never written to the DB - used to give a
    dry-run preview row an empty/None id. (`pk is None` won't do: BaseModel assigns
    a ULID default at construction, so an unsaved row still has a pk.)"""
    return action._state.adding


def watch_action_wire(
    action: WatchAction, *, known: frozenset[str] | None = None, names: Mapping[ActionResource, str] | None = None
) -> WatchActionWire | None:
    """One action's wire shape (redacted typed config + display summary). `id` is
    empty for an UNSAVED row (a dry-run preview built in memory), real for a
    persisted one - so previews and reads share this one serializer.

    `known` is the known-kinds set, and `names` the names of the
    resources the steps send to (`resource_names_of`); pass both when
    rendering a LIST so each is read once, not per row. Omit them for a
    single row.

    Two at-rest degrades keep a `many` read from 500-ing on one bad row:
    - a config that no longer types renders with `config=None`: one that won't
      load or redact (`_action_redacted` returns None), or one that loads but
      doesn't fit its wire member (the shared reader sets `config_unreadable`,
      logged here). The summary falls back to empty on its own.
    - a `kind` that isn't a known action kind can't select ANY union member, so
      the row is SKIPPED (returns None) and the caller drops it. The
      set(WatchActionKind) subset-of known_kinds() invariant test rules this out
      for live data; this is the corrupt-kind-column backstop, mirroring the run
      wire's kind guard."""
    kind = str(action.kind)
    ref = "preview" if _is_unsaved(action) else action.id
    if kind not in (known if known is not None else known_kinds()):
        logger.error("action %s has an unrenderable kind=%s; skipping the row", ref, kind)
        return None
    common = {
        "id": "" if _is_unsaved(action) else str(action.id),
        "kind": kind,
        "rank": action.rank,
        "summary": _action_summary(action),
        "created_at": action.created_at,
    }
    resource_name = None
    if (resource := action.known_resource) is not None:
        names = names if names is not None else resource_names_of([action])
        resource_name = names.get(resource)
    # A config that doesn't fit reads as config=None with `config_unreadable`
    # (the shared reader); only the row's own fields can still fail here.
    wire = build_watch_action_wire(config=_action_redacted(action), resource_name=resource_name, **common)
    if wire.config_unreadable:
        # The shared reader kept the row with config None (`config_unreadable`):
        # still a stored config that no longer types, so it's logged here.
        logger.error("action %s config failed to type (kind=%s); rendering config=null", ref, kind)
    return wire


def _preview_row(action: WatchActionInput, rank: int, *, action_svc: WatchActionService) -> WatchAction:
    """The not-yet-persisted row a whole-watch dry run previews. Re-validates
    the config (shape + policy) so it redacts the SAME normalized blob the
    single-action dry run does, and sets it through the writers' own
    `apply_config`, so it names the resource it points at (a saved webhook,
    a saved signal) as the saved step would.

    Caveat: validate-only, with no by-id merge - so a secret left masked (***) on
    an EDIT previews as *** while the real apply restores the prior value via
    merge_config. Display is identical (both redact to ***); a masked URL with
    nothing behind it to restore, which the real apply refuses (a webhook's or
    an OpenBower step's own URL, `URL_MASKED_REFUSAL`), previews as accepted.
    The single-action edit path (set_config) DOES merge, so it's exact there."""
    row = WatchAction(account_id=action_svc.account_id, kind=action.kind, rank=rank)
    # `action.config` is the typed union member's config model; the registry
    # re-runs shape + policy from its dict form (the persisted blob is kind-less).
    action_svc.apply_config(row, validate_config(action.kind, action.config.model_dump(mode="json")))
    return row


def watch_action_mutation(action: WatchAction, *, dry_run: bool) -> WatchActionMutationResponse:
    """One action's add / edit / move response (real or `?dry_run=true`). NESTS the typed
    action node under `action` (the response is no longer a flat WatchActionWire,
    since the union alias can't be subclassed to null the id). The nested node's
    `id` reflects PERSISTENCE, not the dry_run flag (mirrors `watch_mutation`,
    which keeps the watch id on an update dry-run): a dry-run ADD builds an
    unsaved row, so `action.id` is "" ; a dry-run EDIT targets the existing row,
    whose id is unchanged, so it's shown."""
    # The mutated action's kind was validated on write, so the wire always builds.
    wire = watch_action_wire(action)
    assert wire is not None
    return WatchActionMutationResponse(action=wire, dry_run=dry_run)


def preview_actions(actions: Sequence[WatchActionInput], *, account_id: str) -> list[dict[str, Any]]:
    """A whole-watch dry run's chain as it would save, as wire rows (no rows
    persisted), routed through `watch_action_wire` so redaction, summary and
    the empty id come from one place; its kinds and resources' names
    each read once."""
    action_svc = WatchActionService(account_id=account_id)
    rows = [_preview_row(action, rank, action_svc=action_svc) for rank, action in enumerate(actions)]
    known, names = known_kinds(), resource_names_of(rows)
    # validate_config rejected an unknown kind, so every row builds (never the
    # corrupt-kind None); the filter narrows the type.
    return [wire.model_dump(mode="json") for row in rows if (wire := watch_action_wire(row, known=known, names=names))]
