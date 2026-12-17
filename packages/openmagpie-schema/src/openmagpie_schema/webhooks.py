"""Pure wire schemas for a saved webhook: an account's webhook set up once
(Settings | Webhooks, `magpie webhook`) and named. Where it sends and how it signs in are a `WebhookTarget`, the same
model a step's own target is, so both check, mask and send the same way.

Secrets are masked on every read (`WebhookTarget.target_redacted`): the URL's
path and query, each header value, the auth's secret. An edit that sends a
masked value back keeps the saved one (`target_restored`).
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from openmagpie_schema.text import StoredStr
from openmagpie_schema.watch_enums import WebhookMethod

from .watch_actions import WebhookAuth, WebhookTarget

# How long a saved webhook's name can be (the column's limit).
WEBHOOK_NAME_MAX = 255


class WebhookInput(WebhookTarget):
    """The body of a create or edit (`POST /v1/webhooks`, `PUT
    /v1/webhooks/<id>`): its name and its target. On an edit, a value sent
    back masked keeps the saved one. Read-only fields an edit seed carries
    (`id`, `created_at`) are ignored."""

    name: StoredStr = Field(max_length=WEBHOOK_NAME_MAX)

    model_config = {"extra": "ignore", "hide_input_in_errors": True}

    @field_validator("name")
    @classmethod
    def _check_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("the name is empty")
        return v


class WebhookWire(BaseModel):
    """A saved webhook on every read, its secrets masked: the URL as
    `scheme://host/***`, each header value and the auth's secret as `***`.
    Plain fields (no URL check), so a masked or older value always reads."""

    id: str
    name: str
    url: str
    method: WebhookMethod = WebhookMethod.POST
    headers: dict[str, str] = Field(default_factory=dict)
    auth: WebhookAuth | None = None
    # creator, audit/display only (account-scoped reads, not an ownership filter)
    user_id: str
    created_at: datetime | None = None


class WebhookListResponse(BaseModel):
    """`GET /v1/webhooks` -> `{"items": [...], "next_cursor": ...}`, newest
    first. `next_cursor` is opaque: send it back verbatim as `?after=`; null
    exactly when no more rows exist."""

    items: list[WebhookWire] = Field(default_factory=list)
    next_cursor: str | None = None


class WebhookMutationResponse(WebhookWire):
    """Create / edit response (real and `?dry_run=true`). `id` is absent on a
    create's dry run; `dry_run` is true for a preview."""

    id: str | None = None
    dry_run: bool


class WebhookTestInput(WebhookTarget):
    """`POST /v1/webhooks/test`: send a sample delivery to a target. With
    `webhook_id`, a value sent back masked is the saved webhook's (an edit
    drawer testing before it saves); without, the target is sent as typed."""

    webhook_id: str | None = None

    model_config = {"extra": "ignore", "hide_input_in_errors": True}


class WebhookTestResponse(BaseModel):
    """What the test send got back: `ok` for a 2xx; else the status (when
    one came back) and `error`, what went wrong in a few words. `duration_ms`
    is how long the call took."""

    ok: bool
    http_status: int | None = None
    error: str | None = None
    duration_ms: int = 0


class WebhookStep(BaseModel):
    """A step that sends to a saved webhook: its id, its place in its watch's
    chain (`rank`, 0-based, as every step's place on the wire) and its
    watch."""

    id: str
    rank: int
    watch_id: str
    watch_name: str


class WebhookStepsResponse(BaseModel):
    """`GET /v1/webhooks/{id}/steps`: the steps that send to it, newest first.
    `step_count` is how many; `steps` names the first few."""

    step_count: int = 0
    steps: list[WebhookStep] = Field(default_factory=list)


class WebhookInUseResponse(WebhookStepsResponse):
    """`DELETE /v1/webhooks/{id}` refused (409) while steps send to it: point
    them at another webhook, or their own URL, first."""

    error: Literal["webhook_in_use"] = "webhook_in_use"
    detail: str
