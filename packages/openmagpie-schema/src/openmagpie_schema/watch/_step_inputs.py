"""What a step's input map can name: `GET /v1/actions/<id>/fields` for a
saved step, `GET /v1/watches/<id>/fields?kind=&rank=` for one not added yet
(at `rank`; left out, it goes last).

The item's fields (each source kind's declared ones, across the watch's
feeds) and the steps above the one asking that have outputs (an Extract's
fields), each as its map writes it: an item field by its name, another
step's output as `{"step": <id>, "field": <name>}`. A step takes values only
from a step above it, so no step at or below it is listed.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from ..watch_enums import BowerColumnType


class FieldOption(BaseModel):
    """A value a step's map can name: its field (what the map names), a
    label to show, and, for an OpenBower step, `column_type`: the type a new
    signal's column for it has. A type a newer server added reads as its
    string here."""

    field: str
    label: str
    column_type: BowerColumnType | str | None = Field(default=None, union_mode="left_to_right")


class ItemFieldOption(FieldOption):
    """An item field a step can take."""


class StepOutputsOption(BaseModel):
    """A step with outputs: its id (the `step` a map names), place in the
    chain (`rank`, 0-based), kind, its output fields (`outputs`: each with
    its label and column type; `fields`, their names alone, for a client
    that reads no `outputs`). Only a step that runs before the step asking
    is listed (a step takes values only from steps above it), so `runs_after`
    is always false: kept for clients that still read it."""

    step: str
    rank: int
    kind: str  # a plugin kind may have outputs too
    fields: list[str] = Field(default_factory=list)
    outputs: list[FieldOption] = Field(default_factory=list)
    runs_after: bool = False


class StepInputsResponse(BaseModel):
    """What the step's input map can name: the item's fields and the outputs
    of the steps above it."""

    item: list[ItemFieldOption] = Field(default_factory=list)
    steps: list[StepOutputsOption] = Field(default_factory=list)


class StepInUseStep(BaseModel):
    """A step a refusal names, at its place now: one that takes an output of
    a step someone tried to remove or move below it, or one a moved step
    takes from."""

    id: str
    rank: int = Field(ge=0)
    kind: str


class StepInUseResponse(BaseModel):
    """`DELETE /v1/actions/{id}` refused (409) while other steps take its
    outputs: change those steps first. Not retryable, unlike the 409 a
    concurrent chain change gets (which carries no `error`)."""

    error: Literal["step_in_use"] = "step_in_use"
    detail: str
    steps: list[StepInUseStep] = Field(default_factory=list)
