"""Watches API shapes.

Input: `WatchCreateSerializer` (the HTTP request-validation boundary,
delegating each action's `config` blob to the watches registry / Pydantic
union) and `validate_feed_ids` (shared with a change, whose body is the
contract's own `WatchChangeInput`, validated in the view). Output: plain builders (`watch_wire` / `watch_view` /
`watch_mutation`; a step's own, `watch_action_wire`, in `serializers/steps.py`) populating the shared
`openmagpie_schema.watch` models, so the server is their authority and
the CLI imports the same classes.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from pydantic import ValidationError as PydanticValidationError
from rest_framework import serializers

from common.pydantic_errors import pydantic_errors_to_drf
from feeds.models import Feed
from feeds.services import FeedService
from openmagpie_schema.watch import (
    PATH_MAX_ACTIONS,
    WATCH_MAX_FEEDS,
    WatchActionInput,
    WatchChangeResponse,
    WatchFeedSummary,
    WatchListResponse,
    WatchMutationResponse,
    WatchView,
    WatchWire,
    build_watch_action_input,
)
from openmagpie_schema.watch_actions import ActionResource
from watches.models import Watch, WatchAction
from watches.policy import PolicyError, policy_error_body
from watches.registry import known_kinds, masked_secret_refusal, validate_config
from watches.serializers.steps import resource_names_of, watch_action_wire
from watches.services import WatchActionService
from watches.services.watches._actions import ChainFullError
from watches.services.watches._resources import ResourceGoneError
from watches.services.watches._step_input_checks import ChainStep, problem

logger = logging.getLogger("watches")


# ── Input ──────────────────────────────────────────────────────────────


class WatchCreateSerializer(serializers.Serializer):
    """Envelope for POST/PUT /v1/watches. `feed_ids` is the subscription
    set; `actions` is the initial path's ordered chain. Each action is
    `{kind, config}` (kind adjacent to its blob, k8s-style) ; `config` is
    validated per `kind` via the watches registry.

    Mirrors `FeedCreateSerializer`: the kind-specific shapes are NOT
    re-declared as DRF fields ; the registry validates them and pydantic
    errors map to DRF's nested 400 at the right path."""

    name = serializers.CharField(max_length=255, trim_whitespace=True)
    is_active = serializers.BooleanField(default=True)
    feed_ids = serializers.ListField(
        child=serializers.CharField(max_length=26), default=list, max_length=WATCH_MAX_FEEDS
    )
    # Refused in the words a single add uses (ChainFullError), before anything is written.
    actions = serializers.ListField(
        child=serializers.DictField(),
        default=list,
        max_length=PATH_MAX_ACTIONS,
        error_messages={"max_length": str(ChainFullError())},
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        validate_feed_ids(attrs.get("feed_ids") or [], account_id=self.context["account_id"])
        validated_actions: list[WatchActionInput] = []
        steps: list[ChainStep] = []  # as the input-map check sees them
        errors: dict[str, Any] = {}
        kinds = known_kinds()  # read once; the registry is fixed for the request
        action_svc = WatchActionService(account_id=self.context["account_id"])
        resources: dict[int, ActionResource | None] = {}  # what each step points at
        raws = attrs.get("actions") or []
        for i, raw in enumerate(raws):
            kind = raw.get("kind") if isinstance(raw, dict) else None
            config = raw.get("config") if isinstance(raw, dict) else None
            if kind not in kinds:
                errors[str(i)] = {"kind": [f"unknown action kind {kind!r}; known: {sorted(kinds)}"]}
                continue
            if not isinstance(config, dict):
                errors[str(i)] = {"config": ["this field is required and must be an object"]}
                continue
            try:
                # shape + policy ; the persisted blob is the normalized dump.
                typed = validate_config(kind, config)
            except PydanticValidationError as exc:
                errors[str(i)] = {"config": pydantic_errors_to_drf(exc)}
                continue
            except PolicyError as exc:
                errors[str(i)] = {"config": [str(exc)]}
                continue
            action_id = raw.get("id") if isinstance(raw.get("id"), str) else ""
            if not action_id and typed.has_masked_secret():
                errors[str(i)] = policy_error_body(PolicyError(masked_secret_refusal(kind)))
                continue
            if words := action_svc.llm_refusal(kind):
                errors[str(i)] = policy_error_body(PolicyError(words))
                continue
            resources[i] = action_svc.resource_of(typed)
            steps.append(ChainStep(id=action_id or None, kind=kind, config=typed))
            validated_actions.append(
                build_watch_action_input(id=action_id, kind=kind, config=typed.model_dump(mode="json"))
            )
        # Resources not the account's, one read per kind, refused under their
        # step before anything is written: a dry run writes nothing, and a
        # write's own check (its lock) would refuse the whole edit at once.
        missing = action_svc.missing_resources(resources.values())
        for i, resource in resources.items():
            if resource is not None and resource in missing:
                errors[str(i)] = policy_error_body(ResourceGoneError(resource))
        # An output taken from a step that isn't in the submitted chain, before
        # anything is written (a create's watch row included).
        if not errors and (found := problem(steps)) is not None:
            errors[str(found.index)] = {"config": found.errors()}
        if errors:
            raise serializers.ValidationError({"actions": errors})
        attrs["actions"] = validated_actions
        return attrs


def validate_feed_ids(feed_ids: list[str], *, account_id: str) -> None:
    """Every subscribed feed must exist in the caller's account ; else a watch
    could silently subscribe to a non-existent or cross-account feed and still
    save. Nested 400 at `feed_ids.N`, mirroring the `actions.N` idiom."""
    if not feed_ids:
        return
    present = FeedService(account_id=account_id).existing_ids(feed_ids)
    errors = {str(i): ["no such feed in this account"] for i, fid in enumerate(feed_ids) if fid not in present}
    if errors:
        raise serializers.ValidationError({"feed_ids": errors})


# ── Output (a step's own shape: `serializers/steps.py`) ───────────────────


def watch_wire(watch: Watch, *, feed_ids: list[str]) -> WatchWire:
    """The kind-independent envelope. Tolerates an unsaved instance
    (dry-run): id empty, created_at None."""
    return WatchWire(
        id=str(watch.id),
        name=watch.name,
        is_active=watch.is_active,
        feed_ids=feed_ids,
        user_id=str(watch.user_id),
        created_at=watch.created_at,
    )


def watch_list_page(
    rows: list[Watch], *, limit: int, feed_ids_by_watch: Callable[[list[Watch]], dict[str, list[str]]]
) -> WatchListResponse:
    """A page of watches from `rows`, read with `limit + 1` (the extra row
    only proves a next page exists): trimmed, each with its feed ids (one
    query for the page), `next_cursor` null exactly when nothing is left.
    The one builder for every list of watches (the watch list, a feed's
    Watches tab), so their rows can't drift."""
    watches = rows[:limit]
    feed_ids = feed_ids_by_watch(watches)
    return WatchListResponse(
        items=[watch_wire(w, feed_ids=feed_ids[str(w.id)]) for w in watches],
        next_cursor=str(watches[-1].id) if len(rows) > limit else None,
    )


def _feed_summaries(feeds: list[tuple[Feed, int]]) -> list[WatchFeedSummary]:
    """The feeds a watch reads, as every watch answer carries them."""
    return [
        WatchFeedSummary(id=str(feed.id), name=feed.name, is_active=feed.is_active, source_count=count)
        for feed, count in feeds
    ]


def watch_view(
    watch: Watch, *, feed_ids: list[str], actions: list[WatchAction], feeds: list[tuple[Feed, int]]
) -> WatchView:
    """GET-detail response: envelope + the initial path's ordered chain +
    the feeds it reads (each with its source count)."""
    known, names = known_kinds(), resource_names_of(actions)  # each read once for the chain
    return WatchView(
        **watch_wire(watch, feed_ids=feed_ids).model_dump(),
        actions=[wire for a in actions if (wire := watch_action_wire(a, known=known, names=names)) is not None],
        feeds=_feed_summaries(feeds),
    )


def watch_mutation(
    watch: Watch,
    *,
    feed_ids: list[str],
    actions: list[WatchAction],
    feeds: list[tuple[Feed, int]],
    dry_run: bool,
) -> WatchMutationResponse:
    """Create / edit response: envelope + chain + feeds + dry_run, so the
    CLI's confirm-preview and the web's saved watch show the whole watch."""
    known, names = known_kinds(), resource_names_of(actions)  # each read once for the chain
    return WatchMutationResponse(
        **watch_wire(watch, feed_ids=feed_ids).model_dump(),
        actions=[wire for a in actions if (wire := watch_action_wire(a, known=known, names=names)) is not None],
        feeds=_feed_summaries(feeds),
        dry_run=dry_run,
    )


def watch_change(
    watch: Watch,
    *,
    feed_ids: list[str],
    actions: list[WatchAction],
    feeds: list[tuple[Feed, int]],
    backfill_id: str | None,
) -> WatchChangeResponse:
    """PATCH response: the detail view plus the backfill a start with earlier
    posts queued (None otherwise)."""
    known, names = known_kinds(), resource_names_of(actions)  # each read once for the chain
    return WatchChangeResponse(
        **watch_wire(watch, feed_ids=feed_ids).model_dump(),
        actions=[wire for a in actions if (wire := watch_action_wire(a, known=known, names=names)) is not None],
        feeds=_feed_summaries(feeds),
        backfill_id=backfill_id,
    )
