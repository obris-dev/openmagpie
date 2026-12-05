"""Wire shapes for changing a feed's sources a batch at a time: checking a batch
before it is added, adding it, removing some, and the refusal a feed delete
gets while watches use it.

Sources are added and removed, never edited (a source IS its settings; the
one change is moving its polling position, `SourceSeekResult`). A batch is
checked row by row so every problem belongs to the row that has it.
"""

from enum import StrEnum

from pydantic import BaseModel, Field

from .feed import SourceInput

# The most rows one check / add / remove takes, so a paste or an import can't
# turn one request into an unbounded write.
SOURCE_BATCH_MAX = 1000


class SourceCheckStatus(StrEnum):
    """What adding a row would do: `new` adds it; `exists` is already on the
    feed (skipped); `duplicate` repeats an earlier row of the same batch
    (skipped); `invalid` can't be added (`error` says why)."""

    NEW = "new"
    EXISTS = "exists"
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
    """`POST /v1/feed-sources/check` and `POST /v1/feeds/{id}/sources`: the rows
    to check or add. The server validates each row on its own (an invalid row is
    reported, not a 400 for the whole batch), so this is the shape a client
    sends, not one the server parses in one go."""

    sources: list[SourceInput] = Field(default_factory=list, max_length=SOURCE_BATCH_MAX)


class SourceCheckResponse(BaseModel):
    """`POST /v1/feed-sources/check` (no feed yet: the new-feed page). Never
    reports `exists`."""

    rows: list[SourceCheckRow] = Field(default_factory=list)


class SourceAddResult(BaseModel):
    """`POST /v1/feeds/{id}/sources` (`?dry_run=true` previews). Adds every `new`
    row in one go; refused (400, with the rows) if any row is `invalid`. `added`
    is how many were (or would be) added, `source_count` the feed's total after."""

    rows: list[SourceCheckRow] = Field(default_factory=list)
    added: int
    source_count: int
    dry_run: bool = False


class SourceRemoveInput(BaseModel):
    """`DELETE /v1/feeds/{id}/sources`: the ids of the feed's sources to remove.
    Ids that aren't this feed's are ignored."""

    ids: list[str] = Field(min_length=1, max_length=SOURCE_BATCH_MAX)


class SourceRemoveResult(BaseModel):
    """How many sources were removed and the feed's total after."""

    removed: int
    source_count: int


class FeedInUseWatch(BaseModel):
    """A watch that subscribes to a feed someone tried to delete."""

    id: str
    name: str


class FeedInUseError(BaseModel):
    """`DELETE /v1/feeds/{id}` refused (409) while watches subscribe to the feed:
    remove it from those watches first."""

    error: str = "feed_in_use"
    detail: str
    watches: list[FeedInUseWatch] = Field(default_factory=list)
