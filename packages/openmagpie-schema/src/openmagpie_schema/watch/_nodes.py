"""Action-node wire shapes: the per-kind discriminated union a watch's steps
are read as (the write side, `WatchActionInput`, is `_node_inputs`).

Split from the watch package's envelopes so each module stays under the line
cap and holds one concern. `config` is the PURE typed kind-specific shape (NO
`kind` nested inside); `kind` is the sibling discriminator the union keys on.
The server + the CLI + the web all generate from these, so `switch (action.kind)`
narrows `config` to its exact type.
"""

from datetime import datetime
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    Field,
    ModelWrapValidatorHandler,
    PrivateAttr,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from .._unions import KIND_MAX_LENGTH, reject_builtin_kind
from ..watch_actions import (
    BowerConfig,
    ExtractConfig,
    LogConfig,
    SemanticFilterConfig,
    SlackConfig,
    WatchActionConfigSummary,
    WebhookConfig,
)
from ..watch_enums import BUILTIN_ACTION_KINDS, WatchActionKind

# Built-in action kinds (the shared exported set); the plugin fallback members reject
# these so a malformed built-in config can't be absorbed as a raw blob.
_BUILTIN_KINDS = BUILTIN_ACTION_KINDS

# An action node is a discriminated union keyed by `kind`. `config` is the PURE
# kind-specific typed shape (NO `kind` nested inside; `kind` is the sibling
# discriminator the union keys on). This is the single typed source both the CLI
# and the web generate from, so `switch (action.kind)` narrows `config` to its
# exact type. The server validates + builds these via the kind registry.


class WatchActionWireFields(BaseModel):
    """Kind-independent fields every action node carries on the wire.

    `id` is "" only on a dry-run preview (the action isn't persisted yet); a
    real read always carries it. `summary` is the server-built display
    projection; `config` (typed, per member) is the authoritative shape."""

    id: str = ""
    rank: int
    summary: WatchActionConfigSummary = Field(default_factory=WatchActionConfigSummary)
    created_at: datetime | None = None
    resource_name: str | None = Field(
        default=None,
        description="A step that points at a resource (a saved webhook, its config's `webhook_id`; a saved "
        "OpenBower signal, its `signal_id`; an LLM or Slack connection, its `connection_id`): that resource's name, "
        "null when it's gone. Read only.",
    )
    _config_unreadable: bool = PrivateAttr(default=False)

    @property
    def config_unreadable(self) -> bool:
        """Set by the reader, never sent and never taken from a body: the
        config came but didn't fit this reader's model of its kind (a newer
        server's shape, read by an older client), so it reads as None; the
        rest of the step, and the response around it, still read. A client
        says "update" rather than "corrupt"."""
        return self._config_unreadable


# The WIRE config is Optional for two degrades, never for a config that reads:
# the server sends None for one that no longer types (a manual DB edit, a
# tightened schema) rather than 500 the list, mirroring the run wire's
# `result: <Typed> | None`; and a reader older than the server reads a config
# that doesn't fit its model as None (`config_unreadable`, below). The INPUT
# members below keep config REQUIRED (you can't author an action without one).
class _BuiltinActionWire(WatchActionWireFields):
    """A built-in kind's wire member: its config is typed, so a reader older
    than the server may not fit it (a plugin kind's is a plain dict, which
    always reads, so its member has no need of this)."""

    @model_validator(mode="wrap")
    @classmethod
    def _read_what_fits(cls, data: Any, handler: ModelWrapValidatorHandler[Self]) -> Self:
        """A tolerant reader: a step whose config alone doesn't validate reads
        with `config` None and `config_unreadable` set, so one step newer
        than this reader can't fail a whole watch. Anything else wrong (its
        `id`, `rank`, `kind`) still fails."""
        try:
            return handler(data)
        except ValidationError as exc:
            config_only = (
                isinstance(data, dict)
                and data.get("config") is not None
                and all(error["loc"][:1] == ("config",) for error in exc.errors())
            )
            if not config_only:
                raise
        read = handler({**data, "config": None})
        read._config_unreadable = True
        return read


class SemanticFilterActionWire(_BuiltinActionWire):
    kind: Literal[WatchActionKind.SEMANTIC_FILTER] = WatchActionKind.SEMANTIC_FILTER
    config: SemanticFilterConfig | None = None


class ExtractActionWire(_BuiltinActionWire):
    kind: Literal[WatchActionKind.EXTRACT] = WatchActionKind.EXTRACT
    config: ExtractConfig | None = None


class LogActionWire(_BuiltinActionWire):
    kind: Literal[WatchActionKind.LOG] = WatchActionKind.LOG
    config: LogConfig | None = None


class BowerActionWire(_BuiltinActionWire):
    kind: Literal[WatchActionKind.BOWER] = WatchActionKind.BOWER
    config: BowerConfig | None = None


class SlackActionWire(_BuiltinActionWire):
    kind: Literal[WatchActionKind.SLACK] = WatchActionKind.SLACK
    config: SlackConfig | None = None


class WebhookActionWire(_BuiltinActionWire):
    kind: Literal[WatchActionKind.WEBHOOK] = WatchActionKind.WEBHOOK
    config: WebhookConfig | None = None


class PluginActionWire(WatchActionWireFields):
    """Fallback wire member for a plugin (non-built-in) action kind. `kind` is any
    non-built-in string; `config` is an untyped blob (a fork's typed config schema
    lives in the fork's own contract, and its web/CLI narrow on `kind`). Selected
    only when no built-in discriminator matches (see the left-to-right union)."""

    kind: str = Field(min_length=1, max_length=KIND_MAX_LENGTH)
    config: dict[str, Any] | None = None

    @field_validator("kind")
    @classmethod
    def _not_builtin(cls, v: str) -> str:
        return reject_builtin_kind(v, _BUILTIN_KINDS)


# One action node on the wire, keyed by `kind`: the built-ins as a
# discriminated union, then a left-to-right fallthrough to the plugin member for
# any other kind. A built-in tag always takes its typed branch; a built-in whose
# config doesn't fit reads there with config=None and `config_unreadable` set
# (`_BuiltinActionWire`; the server logs it), and the plugin member rejects
# built-in kinds, so a bad built-in config is never absorbed as a raw dict.
_BuiltinWatchActionWire = Annotated[
    SemanticFilterActionWire
    | ExtractActionWire
    | LogActionWire
    | WebhookActionWire
    | BowerActionWire
    | SlackActionWire,
    Field(discriminator="kind"),
]
WatchActionWire = Annotated[_BuiltinWatchActionWire | PluginActionWire, Field(union_mode="left_to_right")]

# The union is a type alias, not a class, so it has no `.model_validate`; this
# adapter is the single validation entry (both the server builders and the CLI
# response parsing go through it). Keys on the sibling `kind`.
watch_action_wire_adapter: TypeAdapter[WatchActionWire] = TypeAdapter(WatchActionWire)


def build_watch_action_wire(
    *,
    kind: WatchActionKind | str,
    rank: int,
    config: dict[str, Any] | None,
    id: str = "",
    summary: WatchActionConfigSummary | None = None,
    created_at: datetime | None = None,
    resource_name: str | None = None,
) -> WatchActionWire:
    """Build a WatchActionWire union member from its parts. `config` is the PURE
    kind-specific config dict (NO `kind` nested inside); `kind` is the sibling
    discriminator the union keys on. Validates through the adapter so the right
    member is selected and `config` typed to it. `config=None` is a degrade
    (a stored config that no longer types, or one an older CLI can't read),
    which the wire member's Optional config accepts."""
    payload: dict[str, Any] = {"id": id, "kind": kind, "rank": rank, "config": config}
    if summary is not None:
        payload["summary"] = summary
    if created_at is not None:
        payload["created_at"] = created_at
    if resource_name is not None:
        payload["resource_name"] = resource_name
    return watch_action_wire_adapter.validate_python(payload)
