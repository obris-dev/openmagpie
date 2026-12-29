"""Watches API resource client.

Wraps the `/v1/watches` endpoints. ALL shapes live ONCE in the shared
`openmagpie_schema.watch` package (the server is the authority) and are
imported verbatim here — including the write envelope `WatchInput`, which
the CLI constructs. No CLI-side copy. Mirrors `api/feed.py`.
"""

from __future__ import annotations

import builtins
from typing import Any

from openmagpie_schema.backfill import BackfillJob, BackfillListResponse, BackfillPreview
from openmagpie_schema.watch import (
    BowerConnectInput,
    BowerConnectResponse,
    StepInputsResponse,
    StepMoveInput,
    StepTestResponse,
    WatchActionMutationResponse,
    WatchActionWire,
    WatchChangeInput,
    WatchChangeResponse,
    WatchInput,
    WatchListResponse,
    WatchMutationResponse,
    WatchView,
    WatchWire,
    build_watch_action_input,
    watch_action_wire_adapter,
)

from .. import routes
from ..http import MagpieClient

__all__ = [
    "BackfillJob",
    "BackfillListResponse",
    "BackfillPreview",
    "WatchActionMutationResponse",
    "WatchApi",
    "WatchChangeResponse",
    "WatchInput",
    "WatchListResponse",
    "WatchMutationResponse",
    "WatchView",
    "WatchWire",
]


def _action_body(kind: str, config: dict[str, Any]) -> dict[str, Any]:
    """The single-action add/edit request body, built from the shared typed
    `WatchActionInput` envelope rather than hand-rolled - one definition of the
    `{kind, config}` wire shape. `id` is minted server-side; `rank` (add only) is
    layered on by the caller."""
    # Exclude id (server-minted, never sent) + rank (add re-layers it from the
    # caller below; edit never positions) - so the dump is exactly {kind, config}.
    return build_watch_action_input(kind=kind, config=config).model_dump(mode="json", exclude={"id", "rank"})


class WatchApi:
    """Resource client for `/v1/watches`."""

    def __init__(self, http: MagpieClient) -> None:
        self._http = http

    def create(self, body: dict[str, Any], *, dry_run: bool = False) -> WatchMutationResponse:
        params = {"dry_run": "true"} if dry_run else None
        raw = self._http.post(routes.watches.collection, json_body=body, params=params)
        return WatchMutationResponse.model_validate(raw)

    def list(
        self,
        *,
        after: str | None = None,
        limit: int | None = None,
        feed_id: str | None = None,
        webhook_id: str | None = None,
        signal_id: str | None = None,
        connection_id: str | None = None,
    ) -> WatchListResponse:
        """One page of watches (cursor-paginated, newest-first by ULID pk).
        `after` = id of the last watch from the previous page; omit on the
        first call. `next_cursor` is None when there are no more rows.
        `feed_id` narrows it to the watches that read that feed, and
        `webhook_id` / `signal_id` to the ones with a step that sends to
        that saved webhook / signal, `connection_id` to the ones with a step
        that runs on that LLM connection (each its own route, same shape)."""
        params: dict[str, Any] = {}
        if after:
            params["after"] = after
        if limit is not None:
            params["limit"] = limit
        route = routes.watches.collection
        # Scoped whenever an id is given, even "" (a 404, never every watch).
        if feed_id is not None:
            # A feed's watches come from the feed's own route (same shape).
            route = routes.feeds.watches(feed_id)
        elif webhook_id is not None:
            route = routes.webhooks.watches(webhook_id)
        elif signal_id is not None:
            route = routes.openbower_signals.watches(signal_id)
        elif connection_id is not None:
            route = routes.connections.watches(connection_id)
        raw = self._http.get(route, params=params or None)
        return WatchListResponse.model_validate(raw)

    def get(self, watch_id: str) -> WatchView:
        """GET one watch (account-scoped). Carries the initial path's
        ordered action chain."""
        raw = self._http.get(routes.watches.detail(watch_id))
        return WatchView.model_validate(raw)

    def update(self, watch_id: str, body: dict[str, Any], *, dry_run: bool = False) -> WatchMutationResponse:
        params = {"dry_run": "true"} if dry_run else None
        raw = self._http.put(routes.watches.detail(watch_id), json_body=body, params=params)
        return WatchMutationResponse.model_validate(raw)

    def set_active(self, watch_id: str, *, is_active: bool) -> WatchChangeResponse:
        """PATCH the active flag only (pause / start): the trigger pass stops or
        starts running this watch. No chain replace, unlike update()."""
        return self.change(watch_id, WatchChangeInput(is_active=is_active))

    def change(self, watch_id: str, change: WatchChangeInput) -> WatchChangeResponse:
        """PATCH a change (the shared contract's `WatchChangeInput`, the fields
        left out unsent): with a start and `occurred_since`, the answer's
        `backfill_id` is the job it queued (None from an older server)."""
        raw = self._http.patch(
            routes.watches.detail(watch_id), json_body=change.model_dump(mode="json", exclude_none=True)
        )
        return WatchChangeResponse.model_validate(raw)

    def delete(self, watch_id: str) -> None:
        self._http.delete(routes.watches.detail(watch_id))

    # ── Actions sub-resource (the chain) ────────────────────────────────

    def list_actions(self, watch_id: str) -> builtins.list[WatchActionWire]:
        raw = self._http.get(routes.watches.actions(watch_id))
        items = (raw or {}).get("items") or []
        return [watch_action_wire_adapter.validate_python(it) for it in items]

    def get_action(self, action_id: str) -> WatchActionWire:
        """GET one action's definition (kind + redacted config + summary) by its
        own id; the watch/chain is resolved server-side, not in the path."""
        raw = self._http.get(routes.actions.detail(action_id))
        return watch_action_wire_adapter.validate_python(raw)

    def get_action_inputs(self, action_id: str) -> StepInputsResponse:
        """GET what a step's input map can name: the item's fields and the
        outputs of the steps above it, each as its map writes it."""
        raw = self._http.get(routes.actions.fields(action_id))
        return StepInputsResponse.model_validate(raw)

    def get_watch_inputs(self, watch_id: str, kind: str, *, rank: int | None = None) -> StepInputsResponse:
        """GET what a step of `kind` added to the watch could take: the same
        answer as a saved step's, before it exists; going in at `rank`, only
        the steps before it are listed (last, when None)."""
        params = {"kind": kind, **({"rank": str(rank)} if rank is not None else {})}
        raw = self._http.get(routes.watches.fields(watch_id), params=params)
        return StepInputsResponse.model_validate(raw)

    def test_action(self, action_id: str) -> StepTestResponse:
        """POST a test from a saved delivery step, as saved: what came back
        (the status, what the receiver took, or why it refused)."""
        return StepTestResponse.model_validate(self._http.post(routes.actions.test(action_id)))

    def add_action(
        self, watch_id: str, kind: str, config: dict[str, Any], *, rank: int | None = None, dry_run: bool = False
    ) -> WatchActionMutationResponse:
        body = _action_body(kind, config)
        if rank is not None:
            body["rank"] = rank
        params = {"dry_run": "true"} if dry_run else None
        raw = self._http.post(routes.watches.actions(watch_id), json_body=body, params=params)
        return WatchActionMutationResponse.model_validate(raw)

    def edit_action(
        self, action_id: str, kind: str, config: dict[str, Any], *, dry_run: bool = False
    ) -> WatchActionMutationResponse:
        params = {"dry_run": "true"} if dry_run else None
        raw = self._http.put(routes.actions.detail(action_id), json_body=_action_body(kind, config), params=params)
        return WatchActionMutationResponse.model_validate(raw)

    def delete_action(self, action_id: str) -> None:
        self._http.delete(routes.actions.detail(action_id))

    def move_action(self, action_id: str, rank: int, *, dry_run: bool = False) -> WatchActionMutationResponse:
        """POST the step to `rank` (its place once moved): the step at its new
        rank. Refused (a coded 400 `step_out_of_order`) when it would run
        before a step whose values it takes, or after one taking its values."""
        params = {"dry_run": "true"} if dry_run else None
        body = StepMoveInput(rank=rank).model_dump(mode="json")
        raw = self._http.post(routes.actions.move(action_id), json_body=body, params=params)
        return WatchActionMutationResponse.model_validate(raw)

    def connect_bower(self, watch_id: str, body: BowerConnectInput, *, dry_run: bool = False) -> BowerConnectResponse:
        """Connect a watch to an OpenBower custom signal, an existing one or
        a new one (by the body's type), saved as the account's, and a bower
        action sending to it: a new one, or the watch's own (`step_id`). Only what the body was given
        is sent, so a setting left out (an action's delivery timing) is the
        server's to keep. A dry run names what it would connect or create."""
        params = {"dry_run": "true"} if dry_run else None
        raw = self._http.post(
            routes.watches.connect_bower(watch_id),
            json_body=body.model_dump(mode="json", exclude_unset=True),
            params=params,
        )
        return BowerConnectResponse.model_validate(raw)

    # ── Backfill (re-run an action over the previous step's passes) ─────

    def preview_backfill(self, action_id: str, *, replace: bool, windows: dict[str, str]) -> BackfillPreview:
        """POST `?dry_run=true` — a synchronous size preview, NO job queued. `windows`
        are the RAW values (`7d` / ISO); the server resolves them. The caller should
        confirm `preview.dry_run` (the server-honored marker) before trusting it."""
        raw = self._http.post(
            routes.actions.backfill(action_id), json_body={"replace": replace, **windows}, params={"dry_run": "true"}
        )
        return BackfillPreview.model_validate(raw)

    def submit_backfill(self, action_id: str, *, replace: bool, windows: dict[str, str]) -> BackfillJob:
        """POST a backfill of `action_id` — QUEUE it (the cron runs it) and return the
        job. `windows` are the RAW values the server resolves against its clock."""
        raw = self._http.post(routes.actions.backfill(action_id), json_body={"replace": replace, **windows})
        return BackfillJob.model_validate(raw)

    def get_backfill(self, backfill_id: str) -> BackfillJob:
        """GET one backfill job's state + progress (the status readback)."""
        raw = self._http.get(routes.action_backfills.detail(backfill_id))
        return BackfillJob.model_validate(raw)

    def list_backfills(self, *, after: str | None = None, limit: int | None = None) -> BackfillListResponse:
        """One page of this account's backfill jobs (newest-first). `after` = id of
        the last job from the previous page; `next_cursor` is None when done."""
        params: dict[str, Any] = {}
        if after:
            params["after"] = after
        if limit is not None:
            params["limit"] = limit
        raw = self._http.get(routes.action_backfills.collection, params=params or None)
        return BackfillListResponse.model_validate(raw)
