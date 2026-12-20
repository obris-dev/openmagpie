"""A step's Send a test, beside the other step contracts (Settings' test of
a saved webhook is `webhooks`): `POST /v1/watches/{id}/actions/test` (the
step as its form would save it) and `POST /v1/actions/{id}/test` (a saved
step as saved), both answering `StepTestResponse`."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from openmagpie_schema.send_test import TestSendResponse

from .._unions import KIND_MAX_LENGTH
from ..watch_actions import MissingInput


class StepTestInput(BaseModel):
    """`POST /v1/watches/{id}/actions/test`: send a test from a delivery step
    (a webhook or an OpenBower step), the step as its form would save it. `id`, a saved step's, keeps its
    masked secrets; leave it out for a step not added yet. `config` is the
    step's raw config: the server restores the saved step's masked secrets
    into it, then checks it as a save would (shape and policy)."""

    # Which kinds send a test is the server's to say (a step that sends
    # anywhere): one it doesn't is refused, `step_not_testable`.
    kind: str = Field(min_length=1, max_length=KIND_MAX_LENGTH)
    config: dict[str, Any]
    id: str = ""

    # Its config carries secrets: a ValidationError's text never shows them.
    model_config = {"extra": "ignore", "hide_input_in_errors": True}


class StepTestResponse(TestSendResponse):
    """What a step's test send got back: a test send's answer (`error` in the
    step's own words) and what the receiver said, when the step's kind reads
    it (OpenBower's): `accepted`, how many rows it took (None when it didn't
    say, or for a kind that doesn't count them), and `detail`, its own words
    on the send, as the run would keep them (none for rows that don't fit)."""

    accepted: int | None = None
    detail: str | None = None
    # The inputs from other steps the test went without, as a run's result
    # keeps them: a test runs no other step, so each went out empty.
    missing: list[MissingInput] = Field(default_factory=list)
    # The same in words, a line per step they come from, said as every client
    # shows them.
    went_empty: list[str] = Field(default_factory=list)
