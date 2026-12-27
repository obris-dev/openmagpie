"""A change to a watch (`PATCH /v1/watches/<id>`): the body every client
builds and the server validates."""

from datetime import timedelta
from typing import Annotated, Self

from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_validator

from ..run_windows import relative_duration
from ..text import ID_MAX, StoredStr
from ._limits import WATCH_MAX_FEEDS, WATCH_OCCURRED_SINCE_MAX_HOURS

# Long enough for any duration up to the limit (`1440m`), short enough that
# nothing past it is parsed.
_OCCURRED_SINCE_MAX_LENGTH = 16


class WatchChangeInput(BaseModel):
    """A change to a watch: any of on/off, the name and the whole feed set,
    never the chain (a full edit replaces that), and with a start,
    `occurred_since`: also run the first step over the items its feeds already
    have from that long ago (`90m`, `2h`, `1d`, up to
    `WATCH_OCCURRED_SINCE_MAX_HOURS`). The one definition of the body, for the
    server, the CLI and the web. A field left out (or null) is left as it
    is; a body naming none is refused."""

    is_active: bool | None = None
    # StoredStr: a NUL is refused (400 under the field); Postgres can't store one.
    name: StoredStr | None = Field(default=None, max_length=255)
    feed_ids: list[Annotated[StoredStr, Field(max_length=ID_MAX)]] | None = Field(
        default=None, max_length=WATCH_MAX_FEEDS
    )
    # After is_active: its check reads it. Never stored, so a plain str (a
    # NUL fails as a duration).
    occurred_since: str | None = Field(default=None, max_length=_OCCURRED_SINCE_MAX_LENGTH)

    model_config = {"extra": "ignore"}

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.strip():
            raise ValueError("Can't be blank.")
        return value.strip()

    @field_validator("occurred_since")
    @classmethod
    def _occurred_since_with_a_start(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value is None:
            return None
        if "is_active" not in info.data:
            # is_active didn't parse: its own error says what's wrong.
            return value
        if info.data["is_active"] is not True:
            raise ValueError("Send it with is_active: true.")
        occurred_since_delta(value)
        return value.strip()

    @model_validator(mode="after")
    def _names_something(self) -> Self:
        if self.is_active is None and self.name is None and self.feed_ids is None:
            raise ValueError("Send is_active, name or feed_ids.")
        return self


def occurred_since_delta(raw: str) -> timedelta:
    """`occurred_since` as a timedelta: a duration from a minute up to
    `WATCH_OCCURRED_SINCE_MAX_HOURS`. Raises `ValueError` with what to send."""
    try:
        delta = relative_duration(raw)
    except ValueError:
        delta = timedelta.max
    if delta is None:
        raise ValueError("Give a duration like 90m, 2h or 1d.")
    if delta < timedelta(minutes=1):
        raise ValueError("Enter at least 1 minute.")
    if delta > timedelta(hours=WATCH_OCCURRED_SINCE_MAX_HOURS):
        raise ValueError(f"Choose up to {WATCH_OCCURRED_SINCE_MAX_HOURS} hours.")
    return delta
