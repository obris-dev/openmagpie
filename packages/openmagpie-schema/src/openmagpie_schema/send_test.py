"""What any Send a test got back, the base of each test's answer: Settings'
test of a webhook (`webhooks.WebhookTestResponse`) and a step's
(`watch.StepTestResponse`, which adds what the receiver said)."""

from __future__ import annotations

from pydantic import BaseModel


class TestSendResponse(BaseModel):
    """What a test send got back: `ok` for a 2xx; else the status (when one
    came back) and `error`, what went wrong in a few words. `duration_ms` is
    how long the call took (0 when nothing was sent)."""

    ok: bool
    http_status: int | None = None
    error: str | None = None
    duration_ms: int = 0
