"""`POST /v1/watches/{id}/actions/test`: a step's Send a test, beside the
other step contracts (Settings' test of a saved webhook is `webhooks`)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from openmagpie_schema.watch_enums import WatchActionKind


class StepTestInput(BaseModel):
    """`POST /v1/watches/{id}/actions/test`: send a test from a webhook step,
    the step as its form would save it. `id`, a saved step's, keeps its
    masked secrets; leave it out for a step not added yet. `config` is the
    step's raw config: the server restores the saved step's masked secrets
    into it, then checks it as a save would (shape and policy)."""

    kind: Literal[WatchActionKind.WEBHOOK]
    config: dict[str, Any]
    id: str = ""

    # Its config carries secrets: a ValidationError's text never shows them.
    model_config = {"extra": "ignore", "hide_input_in_errors": True}
