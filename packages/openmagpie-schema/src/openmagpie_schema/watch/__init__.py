"""Watch API wire shapes (the server-emitted response envelopes) + the
write-side input envelopes the CLI constructs.

SHARED, zero-Django source of truth. The server builds every `/v1/watches`
response THROUGH these (server is the authority) ; the magpie CLI imports
the SAME classes and validates responses against them, so there's no
hand-mirrored copy to drift. The per-kind action `config` / `result` are typed
discriminated unions keyed by `kind` (in `_nodes` / `_node_inputs` / `_runs`) ; their per-kind
shapes live in `watch_actions/`, validated server-side by a kind-keyed registry.

Mirrors `feed.py` (envelope quartet: Wire / ListResponse / View /
MutationResponse) deliberately, so the two primitives read the same.
"""

from datetime import datetime

from pydantic import BaseModel, Field

# The action-node discriminated unions live in `_nodes` (read) and `_node_inputs`
# (write), the audit read-path
# shapes in `_runs`, one run's full detail in `_run_view`, and Activity across
# an account's watches in `_activity` (kept each module under the line cap);
# re-exported here so `from openmagpie_schema.watch import X` keeps working
# for every consumer.
from ._activity import (
    ActivityFigures,
    ActivityItem,
    ActivityListResponse,
    ActivityPoint,
    ActivitySeries,
    ActivitySetup,
    ActivityStep,
    ActivitySummary,
    ActivityWatch,
    ActivityWatchFigures,
)
from ._bower_connect import (
    BOWER_CONNECT_ROUTES,
    BowerConnectColumn,
    BowerConnectExisting,
    BowerConnectInput,
    BowerConnectNew,
    BowerConnectResponse,
    BowerConnectStepNotSavedResponse,
    NewSignalColumn,
    bower_connect_input_adapter,
)
from ._change import WatchChangeInput, occurred_since_delta
from ._kinds import ACTION_KINDS, ActionKindSpec, action_kind
from ._limits import PATH_MAX_ACTIONS, WATCH_MAX_FEEDS, WATCH_OCCURRED_SINCE_MAX_HOURS
from ._node_inputs import (
    BowerActionInput,
    ExtractActionInput,
    LogActionInput,
    PluginActionInput,
    PluginConfigBlob,
    SemanticFilterActionInput,
    SlackActionInput,
    WatchActionInput,
    WatchActionInputFields,
    WebhookActionInput,
    build_watch_action_input,
    watch_action_input_adapter,
)
from ._nodes import (
    BowerActionWire,
    ExtractActionWire,
    LogActionWire,
    PluginActionWire,
    SemanticFilterActionWire,
    SlackActionWire,
    WatchActionWire,
    WatchActionWireFields,
    WebhookActionWire,
    build_watch_action_wire,
    watch_action_wire_adapter,
)
from ._run_view import (
    RUN_DELIVERED_ITEM_VALUE_LENGTH,
    RUN_EXCERPT_LENGTH,
    RunDelivery,
    WatchActionRunView,
    WatchRunJourneyStep,
)
from ._runs import (
    BowerRunWire,
    ExtractRunWire,
    LogRunWire,
    PluginRunWire,
    ResultBlob,
    RunFeed,
    RunFeedItem,
    SemanticFilterRunWire,
    SlackRunWire,
    WatchActionDeliveryListResponse,
    WatchActionDeliveryView,
    WatchActionDeliveryWire,
    WatchActionRunFields,
    WatchActionRunListResponse,
    WatchActionRunSummary,
    WatchActionRunWire,
    WebhookRunWire,
    build_watch_action_run_wire,
    watch_action_run_wire_adapter,
)
from ._step_inputs import (
    FieldOption,
    ItemFieldOption,
    StepInputsResponse,
    StepInUseResponse,
    StepInUseStep,
    StepOutputsOption,
)
from ._step_move import StepMoveInput, StepOutOfOrderResponse
from ._step_test import StepTestInput, StepTestResponse
from ._summary import WatchRunSummary, WatchStepRunCounts

# Public API of the watch package (the envelopes defined here + the action-node
# unions re-exported from `_nodes` and `_node_inputs`). Listed so the re-exports aren't seen as
# unused and `from openmagpie_schema.watch import *` stays well-defined.
__all__ = [
    "ACTION_KINDS",
    "BOWER_CONNECT_ROUTES",
    "PATH_MAX_ACTIONS",
    "RUN_DELIVERED_ITEM_VALUE_LENGTH",
    "RUN_EXCERPT_LENGTH",
    "WATCH_MAX_FEEDS",
    "WATCH_OCCURRED_SINCE_MAX_HOURS",
    "ActionKindSpec",
    "ActivityFigures",
    "ActivityItem",
    "ActivityListResponse",
    "ActivityPoint",
    "ActivitySeries",
    "ActivitySetup",
    "ActivityStep",
    "ActivitySummary",
    "ActivityWatch",
    "ActivityWatchFigures",
    "BowerActionInput",
    "BowerActionWire",
    "BowerConnectColumn",
    "BowerConnectExisting",
    "BowerConnectInput",
    "BowerConnectNew",
    "BowerConnectResponse",
    "BowerConnectStepNotSavedResponse",
    "BowerRunWire",
    "ExtractActionInput",
    "ExtractActionWire",
    "ExtractRunWire",
    "FieldOption",
    "ItemFieldOption",
    "LogActionInput",
    "LogActionWire",
    "LogRunWire",
    "NewSignalColumn",
    "PluginActionInput",
    "PluginActionWire",
    "PluginConfigBlob",
    "PluginRunWire",
    "ResultBlob",
    "RunDelivery",
    "RunFeed",
    "RunFeedItem",
    "SemanticFilterActionInput",
    "SemanticFilterActionWire",
    "SemanticFilterRunWire",
    "SlackActionInput",
    "SlackActionWire",
    "SlackRunWire",
    "StepInUseResponse",
    "StepInUseStep",
    "StepInputsResponse",
    "StepMoveInput",
    "StepOutOfOrderResponse",
    "StepOutputsOption",
    "StepTestInput",
    "StepTestResponse",
    "WatchActionDeliveryListResponse",
    "WatchActionDeliveryView",
    "WatchActionDeliveryWire",
    "WatchActionInput",
    "WatchActionInputFields",
    "WatchActionMutationResponse",
    "WatchActionRunFields",
    "WatchActionRunListResponse",
    "WatchActionRunSummary",
    "WatchActionRunView",
    "WatchActionRunWire",
    "WatchActionWire",
    "WatchActionWireFields",
    "WatchChangeInput",
    "WatchChangeResponse",
    "WatchFeedSummary",
    "WatchInput",
    "WatchListResponse",
    "WatchMutationResponse",
    "WatchRunJourneyStep",
    "WatchRunSummary",
    "WatchStepRunCounts",
    "WatchView",
    "WatchWire",
    "WebhookActionInput",
    "WebhookActionWire",
    "WebhookRunWire",
    "action_kind",
    "bower_connect_input_adapter",
    "build_watch_action_input",
    "build_watch_action_run_wire",
    "build_watch_action_wire",
    "occurred_since_delta",
    "watch_action_input_adapter",
    "watch_action_run_wire_adapter",
    "watch_action_wire_adapter",
]


# ── Watch envelope (read path) ────────────────────────────────────────────


class WatchWire(BaseModel):
    """The envelope every `/v1/watches` response item carries. List-item
    shape and base for the detail / mutation responses.

    `feed_ids` is the watch's subscription set (the WatchFeed rows,
    minus the internal per-feed watermark which never crosses the wire).
    Datetimes are real `datetime` (None pre-save); JSON encoding is the
    renderer's job. `user_id` is creator/audit only (account-scoped
    reads, not an ownership filter)."""

    id: str
    name: str
    is_active: bool
    feed_ids: list[str] = Field(default_factory=list)
    user_id: str
    created_at: datetime | None = None


class WatchListResponse(BaseModel):
    """`GET /v1/watches` -> `{"items": [...], "next_cursor": <id>|None}`.

    Cursor-paginated by ULID pk, newest-first. Pass `?after=<id>` for the
    next page; `next_cursor` is the id to send back. It is null exactly when
    no more rows exist (the server reads one row past the page), so a client
    never asks for an empty page."""

    items: list[WatchWire] = Field(default_factory=list)
    next_cursor: str | None = None


class WatchFeedSummary(BaseModel):
    """One feed a watch reads, as its detail view shows it: enough to list
    and link it without a request per feed."""

    id: str
    name: str
    is_active: bool
    source_count: int


class WatchView(WatchWire):
    """`GET /v1/watches/<id>`, the read view: the envelope plus the
    ordered action chain of the watch's initial path, and the feeds it
    reads (`feeds`, in `feed_ids` order; a feed that is gone is left out).
    v1 has exactly one path, so `actions` is that path's actions by
    `rank` ; the path layer stays hidden on the wire until multi-path
    ships."""

    actions: list[WatchActionWire] = Field(default_factory=list)
    feeds: list[WatchFeedSummary] = Field(default_factory=list)


class WatchChangeResponse(WatchView):
    """`PATCH /v1/watches/<id>`'s answer: the watch, and the backfill a start
    with `occurred_since` queued (`backfill_id`, None otherwise). An older
    server's answer has no `backfill_id`, so a client reads None there too."""

    backfill_id: str | None = None


class WatchMutationResponse(WatchWire):
    """Create / edit response (POST + PUT, real and `?dry_run=true`).
    `id` is absent on a create dry-run preview (server omits the pre-save
    placeholder), hence `str | None`. `dry_run` is True for a
    validation-only preview. Carries the same `actions` and `feeds`
    enrichment as WatchView, so every answer about a watch shows the same
    detail (a preview's `feeds` are the ones the request names)."""

    id: str | None = None
    actions: list[WatchActionWire] = Field(default_factory=list)
    feeds: list[WatchFeedSummary] = Field(default_factory=list)
    dry_run: bool


class WatchActionMutationResponse(BaseModel):
    """Single-action add / edit / move response (POST `/actions`, PUT
    `/actions/<id>`, POST `/actions/<id>/move`, real and `?dry_run=true`).
    `dry_run` is True for a validation-only preview; `action` is the typed
    action node (a discriminated union). An add's dry run persists nothing, so
    its `action.id` is ""; an edit's or a move's carries the step's own id
    (WatchActionWire can't be subclassed to null the id, so the response nests
    the action rather than flattening it as the pre-union shape did)."""

    dry_run: bool
    action: WatchActionWire


class WatchInput(BaseModel):
    """The envelope the CLI constructs for a watch write (request side).
    CLI-owned, distinct from the server-emitted models. `feed_ids` is the
    subscription set; `actions` is the initial path's ordered chain. The
    server creates the Watch + its single WatchPath + WatchFeed rows
    atomically. Extra keys ignored so an edit seed's read-only fields
    drop on round-trip."""

    name: str
    is_active: bool = True
    feed_ids: list[str] = Field(default_factory=list, max_length=WATCH_MAX_FEEDS)
    actions: list[WatchActionInput] = Field(default_factory=list, max_length=PATH_MAX_ACTIONS)

    # A refusal never carries what was sent (a step's URL, header values and
    # sign-in): pydantic reads this from the model validation starts at, so
    # the steps' own flag doesn't reach through this envelope.
    model_config = {"extra": "ignore", "hide_input_in_errors": True}
