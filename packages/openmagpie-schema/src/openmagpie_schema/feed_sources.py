"""Wire shapes for changing a feed's sources a batch at a time: checking a batch
before it is saved, removing some, and the refusal a feed delete gets while
watches use it. (Saving a feed's whole set of sources goes with its settings,
`PUT /v1/feeds/{id}?replace_sources=true`, or alone, `PUT /v1/feeds/{id}/sources`.)

Sources are added and removed, never edited (a source IS its settings; the
one change is moving its polling position, `SourceSeekResult`). A batch is
checked row by row so every problem belongs to the row that has it.
"""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .feed import SourceInput

# The most rows one check / remove / resync takes, so a paste or an import can't
# turn one request into an unbounded write.
SOURCE_BATCH_MAX = 1000


class SourceCheckStatus(StrEnum):
    """What a row of a batch is: `new` can be added; `duplicate` repeats an
    earlier row of the same batch; `invalid` can't be added (`error` says
    why)."""

    NEW = "new"
    DUPLICATE = "duplicate"
    INVALID = "invalid"


class SourceCheckRow(BaseModel):
    """One row of a checked batch, in the order sent. `display` is the source
    as the feed would show it (empty for an invalid row)."""

    index: int
    status: SourceCheckStatus
    display: str = ""
    error: str = ""


class SourceBatchInput(BaseModel):
    """`POST /v1/feed-sources/check`: the rows to check. The server validates each row on its own (an invalid row is
    reported, not a 400 for the whole batch), so this is the shape a client
    sends, not one the server parses in one go."""

    sources: list[SourceInput] = Field(default_factory=list, max_length=SOURCE_BATCH_MAX)


class SourceCheckResponse(BaseModel):
    """`POST /v1/feed-sources/check`: every row's verdict, in the order sent."""

    rows: list[SourceCheckRow] = Field(default_factory=list)


class SourceRemoveInput(BaseModel):
    """`DELETE /v1/feeds/{id}/sources`: the feed's sources to remove, by `ids`
    (ids that aren't this feed's are ignored) or every one (`all: true`, said
    outright so an empty body never empties a feed). Exactly one of the two."""

    ids: list[str] | None = Field(default=None, min_length=1, max_length=SOURCE_BATCH_MAX)
    all: bool = False

    @model_validator(mode="after")
    def _ids_or_all(self) -> "SourceRemoveInput":
        if self.ids is None and not self.all:
            raise ValueError("send `ids` or `all: true`")
        if self.ids is not None and self.all:
            raise ValueError("send `ids` or `all: true`, not both")
        return self


class SourceRemoveResult(BaseModel):
    """How many sources were removed and the feed's total after."""

    removed: int
    source_count: int


class FeedInUseWatch(BaseModel):
    """A watch that subscribes to a feed someone tried to delete."""

    id: str
    name: str


class FeedInUseResponse(BaseModel):
    """`DELETE /v1/feeds/{id}` refused (409) while watches subscribe to the feed:
    remove it from those watches first. `watch_count` is how many; `watches`
    names only the newest few (the feed's Watches tab lists them all)."""

    error: Literal["feed_in_use"] = "feed_in_use"
    detail: str
    watch_count: int = 0
    watches: list[FeedInUseWatch] = Field(default_factory=list)
