"""`POST /v1/watches/<id>/connect-bower`: send a watch's step to an OpenBower
custom signal, a new one or an existing one, saved in Settings | OpenBower:
a new `bower` step, or one of the watch's own pointed at it (`step_id`)."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    Tag,
    TypeAdapter,
    ValidationInfo,
    field_validator,
    model_validator,
)

from ..openbower import (
    OPENBOWER_COLUMN_TEXT_MAX,
    OPENBOWER_SIGNAL_NAME_MAX,
    OPENBOWER_SIGNAL_URL_MAX,
    check_column_label,
    refuse_repeated_labels,
)
from ..text import ID_MAX, StoredStr
from ..urls import check_delivery_url
from ..watch_actions import INPUT_MAP_MAX_ENTRIES, InputRef
from ..watch_actions._delivery import DeliveryCadenceFields
from ..watch_actions._inputs import INPUT_KEY_MAX_LENGTH
from ._nodes import WatchActionWire


class _BowerConnectCommon(DeliveryCadenceFields):
    """What both connects take. `fields` names the item fields to send, in
    column order (empty: an existing signal is matched against every field
    the watch's sources produce; a new one that names no `columns` starts
    with the outputs of the steps before it, then title and url). `name`
    names the signal saved in Settings | OpenBower, as the signals create
    and import do (empty or blank = the watch's name, numbered when another
    signal has it; a name given and taken is refused; a signal already
    saved keeps its own). `step_id`, one of the watch's OpenBower steps, is
    pointed at the signal (only where it sends and its columns change; it
    keeps its own cadence unless the cadence fields are given), else a new
    step goes in at `rank` (None appends it) with the cadence fields'
    (instant when none). A refusal never carries what was sent: a signal's
    webhook URL, or an older client's API key."""

    model_config = {"hide_input_in_errors": True}

    fields: list[Annotated[StoredStr, Field(max_length=INPUT_KEY_MAX_LENGTH)]] = Field(
        default_factory=list, max_length=INPUT_MAP_MAX_ENTRIES
    )
    name: StoredStr = Field(default="", max_length=OPENBOWER_SIGNAL_NAME_MAX)
    rank: int | None = Field(default=None, ge=0)
    # An id's length: longer is no step's, refused before anything is read.
    step_id: str = Field(default="", max_length=ID_MAX)

    @field_validator("name")
    @classmethod
    def _name_trimmed(cls, v: str) -> str:
        # Blank means the default name, as empty does.
        return v.strip()

    @field_validator("step_id", mode="after")
    @classmethod
    def _a_place_or_a_step(cls, v: str, info: ValidationInfo) -> str:
        # On step_id, declared after rank, so the refusal is under it.
        if v and info.data.get("rank") is not None:
            raise ValueError("step_id points an existing step at the signal; leave out rank")
        return v

    @field_validator("fields")
    @classmethod
    def _validate_fields(cls, v: list[str]) -> list[str]:
        names = [name.strip() for name in v]
        if any(not name for name in names):
            raise ValueError("a field name is blank")
        repeated = sorted({name for name in names if names.count(name) > 1})
        if repeated:
            raise ValueError(f"fields repeats {', '.join(repeated)}")
        return names


class BowerConnectExisting(_BowerConnectCommon):
    """Connect an existing signal by its webhook URL as OpenBower shows it:
    its columns are read from the URL and matched to the item fields."""

    webhook_url: StoredStr = Field(max_length=OPENBOWER_SIGNAL_URL_MAX)

    @model_validator(mode="before")
    @classmethod
    def _no_create_fields(cls, data: Any) -> Any:
        if isinstance(data, dict) and any(data.get(name) for name in _CREATE_ONLY):
            raise ValueError("webhook_url connects an existing signal; leave out new_signal and columns")
        return data

    @field_validator("webhook_url")
    @classmethod
    def _validate_url(cls, v: str) -> str:
        return check_delivery_url(v)


class NewSignalColumn(BaseModel):
    """A column of a new signal: its name, and what fills it (`source`: an
    item field, or another step's output). Its type is the server's, from
    the source (an item field's own type; another step's output is text)."""

    label: StoredStr = Field(max_length=OPENBOWER_COLUMN_TEXT_MAX)
    source: InputRef

    _label = field_validator("label")(check_column_label)


class BowerConnectNew(_BowerConnectCommon):
    """Create a new signal in the account's OpenBower, with its saved
    connection (the server and API key, set up once), and save it. Its
    columns are `columns` (each named, with what fills it), a column per
    item field `fields` names, or, with neither, the outputs of the steps
    before it, then the item's title and url. With no usable connection:
    409 `ConnectionNeededResponse`."""

    new_signal: Literal[True]
    columns: list[NewSignalColumn] = Field(default_factory=list, max_length=INPUT_MAP_MAX_ENTRIES)

    @field_validator("columns")
    @classmethod
    def _columns_named_once(cls, v: list[NewSignalColumn], info: ValidationInfo) -> list[NewSignalColumn]:
        # On columns, declared after fields, so the refusal is under it.
        if v and info.data.get("fields"):
            raise ValueError("columns names each column and what fills it; leave out fields")
        refuse_repeated_labels(column.label for column in v)
        return v

    @model_validator(mode="before")
    @classmethod
    def _no_key_in_the_body(cls, data: Any) -> Any:
        if isinstance(data, dict) and any(data.get(name) for name in _OUTDATED):
            raise ValueError(_OUTDATED_REFUSAL)
        return data


# The fields only a new signal takes, refused beside a webhook_url.
_CREATE_ONLY = ("new_signal", "columns")
# What an older client sends to create one: the key is now saved, not sent.
_OUTDATED = ("api_url", "api_key")
_OUTDATED_REFUSAL = (
    "the OpenBower API key is no longer sent with a connect: save it once with "
    "`magpie connection create --kind openbower --url <address>`, then create the signal "
    "with `connect-bower --new` (update the CLI if it has no --new)"
)
_ROUTE_MISSING = (
    "give webhook_url to connect an existing signal, or new_signal: true to create one with the "
    "account's OpenBower connection"
)


# The connect's two routes: the tags `BowerConnectInput` picks between (and
# the first segment of a pydantic error's path, which a 400 leaves out).
BOWER_CONNECT_ROUTES = ("existing", "new")
_EXISTING, _NEW = BOWER_CONNECT_ROUTES


def _route(value: Any) -> str | None:
    """Which connect a body asks for: a webhook_url is an existing signal,
    new_signal (or an older client's api_url / api_key, refused there) a
    new one."""
    if isinstance(value, BaseModel):
        return _EXISTING if isinstance(value, BowerConnectExisting) else _NEW
    if not isinstance(value, dict):
        return None
    if value.get("webhook_url"):
        return _EXISTING
    if value.get("new_signal") or any(value.get(name) for name in _OUTDATED):
        return _NEW
    return None


# The connect's request: one shape per route, picked by which URL it carries.
BowerConnectInput = Annotated[
    Annotated[BowerConnectExisting, Tag(_EXISTING)] | Annotated[BowerConnectNew, Tag(_NEW)],
    Discriminator(_route, custom_error_type="connect_route", custom_error_message=_ROUTE_MISSING),
]
# The one way to validate a connect's body: its errors never carry what was
# sent (a signal's webhook URL, an older client's API key).
bower_connect_input_adapter: TypeAdapter[BowerConnectInput] = TypeAdapter(
    BowerConnectInput, config=ConfigDict(hide_input_in_errors=True)
)


class BowerConnectColumn(BaseModel):
    """One column of the signal: its label, type, what fills it (`source`,
    as a step's map names it: an item field, or another step's output; None
    for an existing signal's column no field matches, left blank), and its
    OpenBower key (empty on a dry run that creates). `field` is the name
    alone ("" when left blank): an item field's, or a step output's, which
    only `source` tells apart."""

    key: str = ""
    label: str
    type: str
    field: str
    source: InputRef | None = None


class BowerConnectResponse(BaseModel):
    """The connect's answer (real and `?dry_run=true`). A dry run adds
    nothing: one that creates names the signal and the columns it would
    make, calling OpenBower not at all; one for an existing signal reads its
    columns and shows how the fields match. A real one carries the signal
    saved in Settings | OpenBower (`signal_id`, `signal_name` its name
    there) and the step as saved, pointing at it. A dry run's `signal_name`
    is the name it would be saved as, and its `signal_id` is null unless the
    signal is already saved; `unmatched_fields` are the chosen item
    fields no column takes, and `left_out_fields` the item fields not sent
    (the ones `fields` left out, or, for a new signal's starting columns,
    the ones it doesn't start with)."""

    dry_run: bool
    external_id: str | None = None
    signal_id: str | None = None
    signal_name: str
    columns: list[BowerConnectColumn] = Field(default_factory=list)
    unmatched_fields: list[str] = Field(default_factory=list)
    left_out_fields: list[str] = Field(default_factory=list)
    action: WatchActionWire | None = None


class BowerConnectStepNotSavedResponse(BaseModel):
    """409 `step_not_saved`: the signal was made (or found) and saved in
    Settings | OpenBower, but the step wasn't saved (`detail` says why). The
    signal and the step's map it would have taken (`column_map`: each column
    key and what fills it, as a step's `columns` names them), so a client
    points a step at it rather than making another."""

    error: Literal["step_not_saved"] = "step_not_saved"
    detail: str
    signal_id: str
    signal_name: str
    column_map: dict[str, InputRef] = Field(default_factory=dict)
