"""A change to a feed (`PATCH /v1/feeds/<id>`): the body every client builds
and the server validates, and its answer."""

from datetime import datetime

from pydantic import BaseModel, Field, ValidationInfo, field_validator

from .feed import FeedView

# Long enough for any time a resync takes (an ISO instant with an offset is
# about 32), short enough that nothing past it is parsed.
_RESYNC_FROM_MAX_LENGTH = 64


class FeedChangeInput(BaseModel):
    """Pause or resume a feed, and with a resume, `resync_from`: also move
    every source to that time in the same step (a keyword, a duration or an
    exact time, as a resync's `to`). The one definition of the body, for the
    server, the CLI and the web. Left out (or null), a resume starts from
    now."""

    is_active: bool
    # After is_active: its check reads it. Never stored, so a plain str.
    resync_from: str | None = Field(default=None, max_length=_RESYNC_FROM_MAX_LENGTH)

    model_config = {"extra": "ignore"}

    @field_validator("resync_from")
    @classmethod
    def _resync_from_with_a_resume(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value is None:
            return None
        if "is_active" not in info.data:
            # is_active didn't parse: its own error says what's wrong.
            return value
        if info.data["is_active"] is not True:
            raise ValueError("Send it with is_active: true.")
        if not value.strip():
            raise ValueError("Can't be blank.")
        return value.strip()


class FeedChangeResponse(FeedView):
    """`PATCH /v1/feeds/<id>`'s answer: the feed, and with `resync_from`, the
    time its sources were moved to (`resynced_to`, None otherwise). An older
    server's answer has no `resynced_to`, so a client that sent `resync_from`
    and reads None knows the resync didn't happen."""

    resynced_to: datetime | None = None
