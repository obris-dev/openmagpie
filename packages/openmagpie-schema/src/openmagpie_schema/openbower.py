"""Pure wire schemas for an account's saved OpenBower signals (Settings |
OpenBower, `magpie openbower signal`): a signal created in OpenBower with
the account's connection, or imported by its webhook URL, named, with the
columns OpenBower lists for it.

A webhook URL's path holds the signal's token, so every read masks it
(`scheme://host/***`); an edit leaves the URL out to keep it (sent back
masked, it's refused). OpenBower's own name for the signal isn't read: the name is the
account's.
"""

from collections.abc import Iterable
from datetime import datetime
from typing import ClassVar, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .resources import ResourceUsedByResponse
from .text import StoredStr
from .urls import check_delivery_url
from .watch_enums import BowerColumnType

# How long a saved signal's name can be (the column's limit).
OPENBOWER_SIGNAL_NAME_MAX = 255
# The longest webhook URL a signal keeps.
OPENBOWER_SIGNAL_URL_MAX = 2048
# The longest id of OpenBower's a signal keeps (OpenBower's own are 26).
OPENBOWER_EXTERNAL_ID_MAX = 128
# How many columns a signal keeps, and how long each one's key, label and
# type may be: a create asks for no more, a read takes no more.
OPENBOWER_SIGNAL_COLUMNS_MAX = 200
OPENBOWER_COLUMN_TEXT_MAX = 255
# Each setting of a saved signal as a person reads it: a refusal said away
# from its box (a CLI line) is led by these, never by the code name
# (`webhook_url`); every setting has words (a test holds it).
OPENBOWER_SIGNAL_FIELD_WORDS: dict[str, str] = {"name": "Name", "webhook_url": "Webhook URL", "columns": "Columns"}


class OpenBowerSignalColumn(BaseModel):
    """A column of the signal, as OpenBower lists it: its key (what a push
    names), its label, its type (OpenBower's vocabulary; one this server
    doesn't know still reads)."""

    key: str
    label: str
    # One of the types this server knows, else as OpenBower says it.
    type: BowerColumnType | str


def _check_name(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("Enter a name.")
    return v


def _check_url(v: str) -> str:
    return check_delivery_url(v.strip(), what="the webhook URL")


def check_column_label(v: str) -> str:
    """A column's name, trimmed; a blank one refused."""
    v = v.strip()
    if not v:
        raise ValueError("Enter the column's name.")
    return v


def refuse_repeated_labels(labels: Iterable[str]) -> None:
    """Refuse two columns named alike (case aside): a signal's columns are
    told apart by name."""
    seen: set[str] = set()
    for label in labels:
        if (folded := label.casefold()) in seen:
            raise ValueError(f"Two columns are named {label}.")
        seen.add(folded)


class OpenBowerSignalColumnSpec(BaseModel):
    """A column a create asks OpenBower for: its label and its type
    (OpenBower makes its key)."""

    label: StoredStr = Field(max_length=OPENBOWER_COLUMN_TEXT_MAX)
    type: BowerColumnType

    model_config = {"extra": "ignore"}

    _label = field_validator("label")(check_column_label)


class OpenBowerSignalCreate(BaseModel):
    """The body of a create (`POST /v1/openbower/signals`): its name (the
    signal's label in OpenBower too) and its columns, made in OpenBower with
    the account's connection."""

    FIELD_WORDS: ClassVar[dict[str, str]] = OPENBOWER_SIGNAL_FIELD_WORDS

    name: StoredStr = Field(max_length=OPENBOWER_SIGNAL_NAME_MAX)
    columns: list[OpenBowerSignalColumnSpec] = Field(max_length=OPENBOWER_SIGNAL_COLUMNS_MAX)

    model_config = {"extra": "ignore"}

    _name = field_validator("name")(_check_name)

    @field_validator("columns")
    @classmethod
    def _columns(cls, v: list[OpenBowerSignalColumnSpec]) -> list[OpenBowerSignalColumnSpec]:
        if not v:
            raise ValueError("Add a column.")
        refuse_repeated_labels(column.label for column in v)
        return v


class OpenBowerSignalImport(BaseModel):
    """The body of an import (`POST /v1/openbower/signals/import`): its name
    and its webhook URL, copied from the signal in OpenBower."""

    FIELD_WORDS: ClassVar[dict[str, str]] = OPENBOWER_SIGNAL_FIELD_WORDS

    name: StoredStr = Field(max_length=OPENBOWER_SIGNAL_NAME_MAX)
    webhook_url: StoredStr = Field(max_length=OPENBOWER_SIGNAL_URL_MAX)

    model_config = {"extra": "ignore", "hide_input_in_errors": True}

    _name = field_validator("name")(_check_name)
    _url = field_validator("webhook_url")(_check_url)


class OpenBowerSignalEdit(BaseModel):
    """The body of an edit (`PATCH /v1/openbower/signals/<id>`): only what
    changes; what's left out stays. A new `webhook_url` must be the same
    signal's (a rotated token), and its columns are read again; the URL is
    never sent back masked to keep it, it's left out."""

    FIELD_WORDS: ClassVar[dict[str, str]] = OPENBOWER_SIGNAL_FIELD_WORDS

    name: StoredStr | None = Field(default=None, max_length=OPENBOWER_SIGNAL_NAME_MAX)
    webhook_url: StoredStr | None = Field(default=None, max_length=OPENBOWER_SIGNAL_URL_MAX)

    model_config = {"extra": "ignore", "hide_input_in_errors": True}

    @field_validator("name")
    @classmethod
    def _checked_name(cls, v: str | None) -> str | None:
        return None if v is None else _check_name(v)

    @field_validator("webhook_url")
    @classmethod
    def _checked_url(cls, v: str | None) -> str | None:
        return None if v is None else _check_url(v)

    @model_validator(mode="after")
    def _something(self) -> "OpenBowerSignalEdit":
        if self.name is None and self.webhook_url is None:
            raise ValueError("Give a new name or a new webhook URL.")
        return self


class OpenBowerSignalWire(BaseModel):
    """A saved signal on every read: its webhook URL masked
    (`scheme://host/***`), OpenBower's id for it (`external_id`, from the URL's
    path), and its columns as OpenBower listed them when it was imported or
    last refreshed."""

    id: str
    name: str
    external_id: str
    webhook_url: str
    columns: list[OpenBowerSignalColumn] = Field(default_factory=list)
    # creator, audit/display only (account-scoped reads, not an ownership filter)
    user_id: str
    created_at: datetime | None = None


class OpenBowerSignalListResponse(BaseModel):
    """`GET /v1/openbower/signals` -> `{"items": [...], "next_cursor": ...}`,
    newest first. `next_cursor` is opaque: send it back verbatim as
    `?after=`; null exactly when no more rows exist."""

    items: list[OpenBowerSignalWire] = Field(default_factory=list)
    next_cursor: str | None = None


class OpenBowerSignalMutationResponse(OpenBowerSignalWire):
    """Create / import / edit / refresh response (real and `?dry_run=true`).
    `id` is null on a create's or an import's dry run; a create's dry run
    makes nothing in OpenBower, so its `external_id` and `webhook_url` are
    null and its columns are the ones asked for (`key` empty: OpenBower
    makes it); `dry_run` is true for a preview."""

    id: str | None = None
    external_id: str | None = None  # type: ignore[assignment]
    webhook_url: str | None = None  # type: ignore[assignment]
    dry_run: bool


class OpenBowerSignalInUseResponse(ResourceUsedByResponse):
    """`DELETE /v1/openbower/signals/{id}` refused (409) while steps send to
    it: the newest few watches they're in (`next_cursor` reads the rest from
    `GET /v1/openbower/signals/{id}/used-by`); point their steps at another
    signal, or a URL of their own, first."""

    error: Literal["openbower_signal_in_use"] = "openbower_signal_in_use"
    detail: str
