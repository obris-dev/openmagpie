"""A step's Send a test, beside the other step contracts (Settings' test of
a saved webhook is `webhooks`): `POST /v1/watches/{id}/actions/test` (the
step as its form would save it) and `POST /v1/actions/{id}/test` (a saved
step as saved), both answering `StepTestResponse`."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from openmagpie_schema.watch_enums import WatchActionKind
from openmagpie_schema.webhooks import WebhookTestResponse


class StepTestInput(BaseModel):
    """`POST /v1/watches/{id}/actions/test`: send a test from a delivery step
    (a webhook or an OpenBower step), the step as its form would save it. `id`, a saved step's, keeps its
    masked secrets; leave it out for a step not added yet. `config` is the
    step's raw config: the server restores the saved step's masked secrets
    into it, then checks it as a save would (shape and policy)."""

    kind: Literal[WatchActionKind.WEBHOOK, WatchActionKind.BOWER]
    config: dict[str, Any]
    id: str = ""

    # Its config carries secrets: a ValidationError's text never shows them.
    model_config = {"extra": "ignore", "hide_input_in_errors": True}


class StepTestResponse(WebhookTestResponse):
    """What a step's test send got back: Settings' answer (`ok`, the status,
    `error` in the step's own words, `duration_ms`) and what the receiver said
    of it: `accepted`, how many rows it took (an OpenBower step; None for a
    kind that doesn't count them), and `detail`, its own words for a refusal
    (OpenBower's: which column, which row)."""

    accepted: int | None = None
    detail: str | None = None
