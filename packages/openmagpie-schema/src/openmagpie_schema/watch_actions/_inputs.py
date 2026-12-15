"""A step's inputs: a map of key -> where each value comes from.

A step's input map (a delivery's `fields` / `columns`) names, under each key,
an item field by its name (`"title"`, a string, as delivery configs always
have) or another step's output (`{"step": "<id>", "field": "company"}`, an
object: a step keeps its id and its kind, so this survives moves). An object
is always a pick, never a literal value, so the two can't be confused.

A step's outputs are what other steps can take from it: `output_fields` on its
config (an Extract's field names), `output_values` on one of its run results.
When the step runs, each item's inputs are read: an output whose step has no
finished run for the item yet (it comes later in the chain, hasn't been
reached, or failed) is None, and the run records why (`missing`). An item
field the item doesn't have is left out instead, as `include_fields` always
has: the item never had it, so there's nothing to wait for or explain.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, Discriminator, Field, StringConstraints, Tag

from ..text import StoredStr, refuse_nul

# An input key, an item field name and a step's output field name alike are
# short identifiers (a step id is a 26-character ULID): one bound for all of
# them, which an Extract's field names use too.
INPUT_KEY_MAX_LENGTH = 64
# How many inputs one step maps: every item field and a full Extract's 64 with
# room to spare, a bound on the per-item work and the stored config.
INPUT_MAP_MAX_ENTRIES = 128


class StepOutput(BaseModel):
    """Another step's output, as an input: `field` of the step whose id is
    `step` (one of its `output_fields`)."""

    step: StoredStr = Field(min_length=1, max_length=INPUT_KEY_MAX_LENGTH)
    field: StoredStr = Field(min_length=1, max_length=INPUT_KEY_MAX_LENGTH)

    # Ignore, not forbid: a key a later release adds to an entry must not make
    # every CLI released before it fail to read the whole watch (this model is
    # vendored into the CLI, which reads stored configs through it).
    model_config = {"extra": "ignore"}


def _input_kind(value: Any) -> str:
    """Which an input is: a string names an item field, anything else is read
    as another step's output (so its errors are that shape's, not both). The
    tag rides in an error's path (`fields.who.step_output.field`), so it's
    named so it can't be read as one of StepOutput's own fields."""
    return "item_field" if isinstance(value, str) else "step_output"


def _not_a_pasted_output(name: str) -> str:
    """Refuse an item field name that is another step's output pasted as text:
    it would name no item field, so the key would be left out of every send."""
    if name.lstrip().startswith("{"):
        raise ValueError('another step\'s output is an object, {"step": ..., "field": ...}, not text')
    return name


# The limits live on the types, so the contract carries them (a generated
# client enforces them too) and an error lands at the entry (`fields.<key>`).
# Stored in a step's config, so no NUL (Postgres can't hold one): a 400 at the
# input, never a 500.
#
# A key of a step's input map: what the step sends the value as.
InputKey = Annotated[str, StringConstraints(min_length=1, max_length=INPUT_KEY_MAX_LENGTH), AfterValidator(refuse_nul)]
# An item field, by name.
ItemFieldName = Annotated[
    str,
    StringConstraints(min_length=1, max_length=INPUT_KEY_MAX_LENGTH),
    AfterValidator(refuse_nul),
    AfterValidator(_not_a_pasted_output),
]

# An item field by name, or another step's output. Named, so the contract
# carries it as one `InputRef` schema the clients share.
type InputRef = Annotated[
    Annotated[ItemFieldName, Tag("item_field")] | Annotated[StepOutput, Tag("step_output")],
    Discriminator(_input_kind),
]


def step_outputs(inputs: Mapping[str, InputRef]) -> dict[str, StepOutput]:
    """The map's inputs taken from other steps, by key (item fields left out)."""
    return {key: ref for key, ref in inputs.items() if isinstance(ref, StepOutput)}


class MissingReason(StrEnum):
    """Why an input from another step was None."""

    NOT_RUN = "not_run"  # no finished run of the step for the item (later in the chain, not reached yet, or gone)
    FAILED = "failed"  # the step's run for the item failed (it may still be retried)
    NO_VALUE = "no_value"  # the step ran without that field (it was added since)
    UNREADABLE = "unreadable"  # the step's run finished but its stored result didn't read


class MissingInput(BaseModel):
    """An input from another step that a run's item went without (it was sent
    as None): its `key`, where it comes from, and why. Each run keeps its own."""

    key: str
    step: str
    field: str
    # A reason added later reads as its string on a client that doesn't know it;
    # a known one reads as the enum (left to right, the enum tried first).
    reason: MissingReason | str = Field(union_mode="left_to_right")


# Where a run's result keeps what its item went without: declared by every
# result model of a kind that takes inputs (a test pins it to each).
MISSING_INPUTS_KEY = "missing"


def result_with_missing(result: Mapping[str, Any], missing: Sequence[MissingInput]) -> dict[str, Any]:
    """A run's `result` with what its item went without under `missing` (the
    key every result model that takes inputs declares): the one place it's
    written, for a run on its own or a batch's runs each with their own."""
    return {**result, MISSING_INPUTS_KEY: [entry.model_dump(mode="json") for entry in missing]}
