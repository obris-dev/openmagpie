"""`GET /v1/actions/<id>/values`: what a delivery step can send.

The post's fields (each source kind's declared ones, across the watch's
feeds) and every other step of the watch that produces values for a post
(an Extract's fields), each a value its map can name: a post field by its
name, a step's value as `{"step": <id>, "field": <name>}`. Any step of the
watch, wherever it sits: one later in the chain hasn't run when the delivery
sends, so its value goes out null (with the reason on the run).
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class PostFieldOption(BaseModel):
    """A post field a delivery can send: its name (what its map names) and a
    label to show."""

    field: str
    label: str


class StepFieldsOption(BaseModel):
    """A step that produces values for a post: its id (the `step` its map
    names), place in the chain (`rank`, 0-based), kind, and fields."""

    step: str
    rank: int
    kind: str  # a plugin kind may produce values too
    fields: list[str] = Field(default_factory=list)


class StepValuesResponse(BaseModel):
    """What the step can send: the post's fields and other steps' values."""

    post: list[PostFieldOption] = Field(default_factory=list)
    steps: list[StepFieldsOption] = Field(default_factory=list)
