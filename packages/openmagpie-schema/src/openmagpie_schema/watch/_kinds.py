"""Every built-in step kind in one table (`ACTION_KINDS`): its config and
result models, its three wire members (the step on a write, on a read, and a
run of it), what it does in its chain (`role`) and whether a step of it can
send a test (`testable`).

A new built-in kind is one entry here plus its own modules. The member
classes and the three unions stay written out (type checkers, `isinstance`
and the web's generated names need real classes), and the guards below hold
each union to this table, in its order, at import. The core executors are
held to `role` and `testable` by a test. Plugin kinds aren't in it: they
register at runtime and read through each union's plugin member.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Any, get_args

from pydantic import BaseModel

from ..watch_actions import (
    BowerConfig,
    BowerResult,
    ExtractConfig,
    ExtractResult,
    LogConfig,
    LogResult,
    SemanticFilterConfig,
    SemanticFilterResult,
    SlackConfig,
    SlackResult,
    WatchActionConfigBase,
    WebhookConfig,
    WebhookResult,
)
from ..watch_enums import ActionRole, WatchActionKind
from ._node_inputs import (
    BowerActionInput,
    ExtractActionInput,
    LogActionInput,
    SemanticFilterActionInput,
    SlackActionInput,
    WebhookActionInput,
    _BuiltinWatchActionInput,
)
from ._nodes import (
    BowerActionWire,
    ExtractActionWire,
    LogActionWire,
    SemanticFilterActionWire,
    SlackActionWire,
    WebhookActionWire,
    _BuiltinWatchActionWire,
)
from ._runs import (
    BowerRunWire,
    ExtractRunWire,
    LogRunWire,
    SemanticFilterRunWire,
    SlackRunWire,
    WebhookRunWire,
    _BuiltinWatchActionRunWire,
)


@dataclass(frozen=True)
class ActionKindSpec:
    """One built-in step kind. `input`, `wire` and `run` are its members of
    `WatchActionInput`, `WatchActionWire` and `WatchActionRunWire`."""

    config: type[WatchActionConfigBase]
    result: type[BaseModel]
    input: type[BaseModel]
    wire: type[BaseModel]
    run: type[BaseModel]
    role: ActionRole
    testable: bool


# In the unions' order, which is the order of the contract's members.
ACTION_KINDS: Mapping[WatchActionKind, ActionKindSpec] = MappingProxyType(
    {
        WatchActionKind.SEMANTIC_FILTER: ActionKindSpec(
            config=SemanticFilterConfig,
            result=SemanticFilterResult,
            input=SemanticFilterActionInput,
            wire=SemanticFilterActionWire,
            run=SemanticFilterRunWire,
            role=ActionRole.FILTER,
            testable=False,
        ),
        WatchActionKind.EXTRACT: ActionKindSpec(
            config=ExtractConfig,
            result=ExtractResult,
            input=ExtractActionInput,
            wire=ExtractActionWire,
            run=ExtractRunWire,
            role=ActionRole.EXTRACT,
            testable=False,
        ),
        WatchActionKind.LOG: ActionKindSpec(
            config=LogConfig,
            result=LogResult,
            input=LogActionInput,
            wire=LogActionWire,
            run=LogRunWire,
            role=ActionRole.DELIVERY,
            testable=False,
        ),
        WatchActionKind.WEBHOOK: ActionKindSpec(
            config=WebhookConfig,
            result=WebhookResult,
            input=WebhookActionInput,
            wire=WebhookActionWire,
            run=WebhookRunWire,
            role=ActionRole.DELIVERY,
            testable=True,
        ),
        WatchActionKind.BOWER: ActionKindSpec(
            config=BowerConfig,
            result=BowerResult,
            input=BowerActionInput,
            wire=BowerActionWire,
            run=BowerRunWire,
            role=ActionRole.DELIVERY,
            testable=True,
        ),
        WatchActionKind.SLACK: ActionKindSpec(
            config=SlackConfig,
            result=SlackResult,
            input=SlackActionInput,
            wire=SlackActionWire,
            run=SlackRunWire,
            role=ActionRole.DELIVERY,
            testable=True,
        ),
    }
)


def action_kind(kind: WatchActionKind | str) -> ActionKindSpec | None:
    """A built-in kind's entry, None for a plugin's (or an unknown) kind."""
    try:
        return ACTION_KINDS[WatchActionKind(kind)]
    except ValueError:
        return None


def _members(union: Any) -> tuple[type, ...]:
    """A built-in union's members, in order (`Annotated[A | B, Field(...)]`)."""
    return get_args(get_args(union)[0])


def _kind_of(member: type[BaseModel]) -> str:
    values = get_args(member.model_fields["kind"].annotation)
    if len(values) != 1:
        raise RuntimeError(f"{member.__name__}.kind must be a one-value Literal, got {values}")
    [value] = values
    return value.value if isinstance(value, Enum) else value


def _annotated(member: type[BaseModel], field: str) -> set[Any]:
    """The classes a member's field is typed as, `None` left out (`X | None`
    reads as {X})."""
    annotation = member.model_fields[field].annotation
    return (set(get_args(annotation)) or {annotation}) - {type(None)}


if set(ACTION_KINDS) != set(WatchActionKind):
    raise RuntimeError(f"ACTION_KINDS {sorted(ACTION_KINDS)} != WatchActionKind {sorted(WatchActionKind)}")
for _name, _union, _field in (
    ("WatchActionInput", _BuiltinWatchActionInput, "input"),
    ("WatchActionWire", _BuiltinWatchActionWire, "wire"),
    ("WatchActionRunWire", _BuiltinWatchActionRunWire, "run"),
):
    _listed = tuple(getattr(spec, _field) for spec in ACTION_KINDS.values())
    if _members(_union) != _listed:
        raise RuntimeError(
            f"{_name}'s built-in members {[m.__name__ for m in _members(_union)]} != "
            f"ACTION_KINDS' {[m.__name__ for m in _listed]}, in order"
        )
for _kind, _spec in ACTION_KINDS.items():
    for _member in (_spec.input, _spec.wire, _spec.run):
        if _kind_of(_member) != _kind.value:
            raise RuntimeError(f"ACTION_KINDS[{_kind.value!r}]: {_member.__name__} is kind {_kind_of(_member)!r}")
    if _kind.value != _spec.config.CONFIG_KIND:
        raise RuntimeError(
            f"ACTION_KINDS[{_kind.value!r}]: {_spec.config.__name__}.CONFIG_KIND is {_spec.config.CONFIG_KIND!r}"
        )
    if _annotated(_spec.input, "config") != {_spec.config} or _annotated(_spec.wire, "config") != {_spec.config}:
        raise RuntimeError(f"ACTION_KINDS[{_kind.value!r}]: its members' config isn't {_spec.config.__name__}")
    if _annotated(_spec.run, "result") != {_spec.result}:
        raise RuntimeError(f"ACTION_KINDS[{_kind.value!r}]: {_spec.run.__name__}.result isn't {_spec.result.__name__}")
