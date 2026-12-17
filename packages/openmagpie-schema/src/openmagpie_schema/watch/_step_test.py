"""`POST /v1/watches/{id}/actions/test`: a step's Send a test, beside the
other step contracts (Settings' test of a saved webhook is `webhooks`)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from openmagpie_schema.watch_enums import WatchActionKind


class StepTestInput(BaseModel):
    """`POST /v1/watches/{id}/actions/test`: send a test from a webhook step,
    the step as its form would save it. `id`, a saved step's, keeps its
    masked secrets; leave it out for a step not added yet."""

    kind: Literal[WatchActionKind.WEBHOOK]
    config: dict[str, Any]
    id: str = ""

    model_config = {"extra": "ignore"}
