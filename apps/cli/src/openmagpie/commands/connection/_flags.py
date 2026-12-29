"""The flags a kind takes beyond its address and key, on `create` and
`edit`: a name and the default for a kind an account keeps several of (its
cardinality), and a default model and reasoning for settings that have them
(their `MODEL_FIELD` / `REASONING_FIELD`). A flag a kind doesn't take is
refused before anything is read or sent."""

from __future__ import annotations

from typing import Any

from openmagpie_schema.connection_kinds import keeps_a_default, keeps_several, kind_label
from openmagpie_schema.connections import ConnectionKind, ConnectionSettingsBase, ReasoningEffort

from .._shared import _abort
from .._shared.connections import DEFAULT_FLAG, MODEL_FLAG, NAME_FLAG, NO_REASONING_FLAG, REASONING_FLAG


def refuse_flags_it_doesnt_take(
    kind: ConnectionKind,
    cls: type[ConnectionSettingsBase],
    *,
    name: str | None,
    default: bool,
    model: str | None,
    reasoning: ReasoningEffort | None,
    no_reasoning: bool = False,
) -> None:
    """Refuse each flag `kind` doesn't take: a name or the default for a
    kind kept one of, a model or reasoning for settings without one; and
    --reasoning with --no-reasoning."""
    if reasoning is not None and no_reasoning:
        _abort(f"Give {REASONING_FLAG} or {NO_REASONING_FLAG}, not both.")
    given = {
        NAME_FLAG: name is not None and not keeps_several(kind),
        DEFAULT_FLAG: default and not keeps_a_default(kind),
        MODEL_FLAG: model is not None and cls.MODEL_FIELD is None,
        REASONING_FLAG: reasoning is not None and cls.REASONING_FIELD is None,
        NO_REASONING_FLAG: no_reasoning and cls.REASONING_FIELD is None,
    }
    if refused := [flag for flag, wrong in given.items() if wrong]:
        _abort(f"{kind_label(kind)} connections don't take {', '.join(refused)}.")


def settings_flags(
    cls: type[ConnectionSettingsBase],
    model: str | None,
    reasoning: ReasoningEffort | None,
    *,
    no_reasoning: bool = False,
) -> dict[str, Any]:
    """The settings `--model`, `--reasoning` and `--no-reasoning` set (only
    those given; --no-reasoning unsets it, so none is sent to the LLM)."""
    flags: dict[str, Any] = {}
    if model is not None and cls.MODEL_FIELD is not None:
        flags[cls.MODEL_FIELD] = model
    if cls.REASONING_FIELD is not None and (reasoning is not None or no_reasoning):
        flags[cls.REASONING_FIELD] = reasoning.value if reasoning is not None else None
    return flags
