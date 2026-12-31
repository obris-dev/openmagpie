"""What uses a saved resource a step points at (a saved webhook, a saved
OpenBower signal, an LLM or a Slack connection: `ActionResourceKind`): its
Used by, the watches with a step that points at it, newest first. Each
kind's delete refused while any do is this shape with its own code
(`WebhookInUseResponse`, `OpenBowerSignalInUseResponse`,
`LLMConnectionInUseResponse`, `SlackConnectionInUseResponse`, one per kind
in `resource_refusals.IN_USE_RESPONSES`)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ResourceUse(BaseModel):
    """A watch with a step that points at the resource: the watch, and how
    many of its steps do."""

    watch_id: str
    watch_name: str
    step_count: int = Field(ge=1)


class ResourceUsedByResponse(BaseModel):
    """`GET .../{id}/used-by` (`/v1/webhooks`, `/v1/openbower/signals`,
    `/v1/connections`): the
    watches with a step that points at it, newest first, a page at a time
    (`?after=<next_cursor>`, `?limit=`). `watch_count` is how many in all;
    `next_cursor` is null when the page holds the last of them."""

    watch_count: int = 0
    watches: list[ResourceUse] = Field(default_factory=list)
    next_cursor: str | None = None
