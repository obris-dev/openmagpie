"""What a delivery sends: a map of output key -> where each value comes from.

A value is an item field, named by a string as delivery configs always have
(`"title"`), or a value another step of the watch produced, an object naming
that step by id (`{"step": "<id>", "field": "company"}`), which is stable
across moves (a step keeps its id and its kind). An object is always a pick,
never a literal to send, so a string and an object can't be confused.

A step value is resolved when the delivery sends: from the step's run for
that item. None yet (the step comes later in the chain, hasn't been reached,
or failed) sends `null` and records why on the delivery's result (`missing`).
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum

from pydantic import BaseModel, Field

# An output key and an item field name alike are short identifiers (a step id
# is a 26-character ULID; a field name is a step's own, e.g. an Extract
# field's, at most 64).
VALUE_KEY_MAX_LENGTH = 64
# How many values one delivery maps: every item field and a full Extract's 64
# with room to spare, a bound on the per-item work and the stored config.
VALUE_MAP_MAX_ENTRIES = 128


class StepValue(BaseModel):
    """A value another step of the watch produced for the item: `field` of
    the step whose id is `step` (an Extract's field name)."""

    step: str = Field(min_length=1, max_length=VALUE_KEY_MAX_LENGTH)
    field: str = Field(min_length=1, max_length=VALUE_KEY_MAX_LENGTH)

    model_config = {"extra": "forbid"}


# An item field by name, or a step's value.
ValueRef = str | StepValue


def check_value_map(values: Mapping[str, ValueRef]) -> None:
    """Raise ValueError when an output key or an item field name is blank or
    too long, or there are too many values: the shared check behind every
    delivery's map (a step value checks its own bounds)."""
    if len(values) > VALUE_MAP_MAX_ENTRIES:
        raise ValueError(f"a delivery sends at most {VALUE_MAP_MAX_ENTRIES} values")
    for key, ref in values.items():
        if not key or len(key) > VALUE_KEY_MAX_LENGTH:
            raise ValueError(f"each key is 1 to {VALUE_KEY_MAX_LENGTH} characters")
        if isinstance(ref, str) and (not ref or len(ref) > VALUE_KEY_MAX_LENGTH):
            raise ValueError(f"each item field name is 1 to {VALUE_KEY_MAX_LENGTH} characters")


def step_values(values: Mapping[str, ValueRef]) -> dict[str, StepValue]:
    """The map's step values, by output key (its item fields left out)."""
    return {key: ref for key, ref in values.items() if isinstance(ref, StepValue)}


class MissingReason(StrEnum):
    """Why a step value went out as null."""

    NOT_RUN = "not_run"  # no finished run of the step for the item (later in the chain, not reached yet)
    FAILED = "failed"  # the step's run for the item failed
    NO_VALUE = "no_value"  # the step ran without that field (it was added since)


class MissingValue(BaseModel):
    """A mapped step value a send went without: the output `key`, where it
    comes from, why, and for how many of the send's items."""

    key: str
    step: str
    field: str
    reason: MissingReason
    items: int = 1
