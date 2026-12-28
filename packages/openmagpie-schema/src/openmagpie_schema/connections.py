"""Pure wire schemas for an account's connections: what it keeps to work with
another service on its own behalf (an OpenBower server, an LLM that speaks
OpenAI's API), set up once (the API, `magpie connection`, Settings).

Each kind is a settings model (`ConnectionSettingsBase`) naming its secret
fields. Core seals those at rest; every read masks them (`***`); an edit that
sends one back masked keeps the saved one (`restored`), unless the address
now points to another server (scheme, host or port), since a key is only sent
where it was issued. A secret left empty (an LLM that takes no key) is no
secret: it's kept in the clear and reads back empty.

A kind is what the connection is for (`openbower`, `llm`). A kind that can
speak several APIs keeps the one it speaks in its settings (`api`): an LLM
connection's `openai_compat` is any server speaking OpenAI's API (OpenAI,
Ollama, vLLM, LM Studio), and another API (Anthropic's) is another settings
model of the same kind. How many of a kind an account keeps is the kind's
`cardinality` (`connection_kinds.CONNECTION_KINDS`): one OpenBower, with no
name; several LLMs, each named, one the default.
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, ClassVar, Literal, Self
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, StringConstraints, field_validator

from .masking import REDACTED, SecretNotKeptError
from .text import StoredStr
from .urls import check_delivery_url, url_origin

# How an OpenBower address is shown in a refusal (example.com: never a real host).
OPENBOWER_EXAMPLE_ADDRESS = "https://openbower.example.com"
# A secret longer than this isn't one anybody pasted.
CONNECTION_SECRET_MAX = 4096
# The longest address a connection keeps (stored and shown in the clear).
CONNECTION_ADDRESS_MAX = 2048
# The longest name a connection keeps, and the longest model name.
CONNECTION_NAME_MAX = 255
CONNECTION_MODEL_MAX = 255


class ConnectionKind(StrEnum):
    """The services an account can connect."""

    OPENBOWER = "openbower"
    LLM = "llm"


# The setting naming the API a connection speaks, for a kind that speaks several.
API_FIELD = "api"


class LLMApi(StrEnum):
    """The API an LLM connection speaks (its settings' `api`)."""

    OPENAI_COMPAT = "openai_compat"


class ReasoningEffort(StrEnum):
    """How hard a reasoning model thinks before it answers, as OpenAI's API
    and Ollama's take it (`reasoning_effort`). Not sent when unset."""

    NONE = "none"
    MINIMAL = "minimal"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    XHIGH = "xhigh"
    MAX = "max"


class ConnectionSettingsBase(BaseModel):
    """One kind's settings, secrets included. `SECRET_FIELDS` are sealed at
    rest and masked on reads; `ADDRESS_FIELD` is where they're used, so a
    masked secret can't follow the connection somewhere else."""

    KIND: ClassVar[ConnectionKind]
    LABEL: ClassVar[str]
    SECRET_FIELDS: ClassVar[tuple[str, ...]]
    ADDRESS_FIELD: ClassVar[str]
    # Each setting as a refusal names it to a person ("API key", never `api_key`);
    # every setting has one (integrations/tests_kinds.py).
    FIELD_WORDS: ClassVar[dict[str, str]]

    model_config = {"extra": "forbid", "hide_input_in_errors": True}

    def secrets(self) -> dict[str, str]:
        """The secrets that are set; one left empty isn't a secret (`public`)."""
        return {name: str(value) for name in self.SECRET_FIELDS if (value := getattr(self, name))}

    def public(self) -> dict[str, Any]:
        """Everything but the secrets that are set: what's stored in the clear."""
        return self.model_dump(mode="json", exclude=set(self.secrets()))

    def masked_secrets(self) -> list[str]:
        return [name for name in self.SECRET_FIELDS if getattr(self, name) == REDACTED]

    def restored(self, prior: Self | None) -> Self:
        """These settings with each secret sent back masked replaced by the
        saved one. Raises `SecretNotKeptError` (naming the field) when there's
        none saved, or when the address points somewhere else (another
        scheme, host or port, as a saved webhook's secret): the secret has to
        be sent again for the new place. A default port, a host's case or a
        path on the same server keeps it."""
        masked = self.masked_secrets()
        if not masked:
            return self
        field = masked[0]
        words = self.FIELD_WORDS.get(field, field)
        if prior is None:
            raise SecretNotKeptError(f"Enter the {words}, not {REDACTED}.", field)
        if url_origin(getattr(self, self.ADDRESS_FIELD)) != url_origin(getattr(prior, self.ADDRESS_FIELD)):
            address = self.FIELD_WORDS.get(self.ADDRESS_FIELD, self.ADDRESS_FIELD)
            raise SecretNotKeptError(f"The {address} changed to a different server. Enter the {words} again.", field)
        return self.model_copy(update={name: getattr(prior, name) for name in masked})


class OpenBowerSettings(ConnectionSettingsBase):
    """An OpenBower server and an API key made in it (Settings | API keys),
    used to create signals."""

    KIND: ClassVar[ConnectionKind] = ConnectionKind.OPENBOWER
    LABEL: ClassVar[str] = "OpenBower"
    SECRET_FIELDS: ClassVar[tuple[str, ...]] = ("api_key",)
    ADDRESS_FIELD: ClassVar[str] = "server_url"
    FIELD_WORDS: ClassVar[dict[str, str]] = {"server_url": "address", "api_key": "API key"}

    server_url: str = Field(max_length=CONNECTION_ADDRESS_MAX)
    api_key: str = Field(min_length=1, max_length=CONNECTION_SECRET_MAX, repr=False)

    @field_validator("server_url")
    @classmethod
    def _check_server_url(cls, v: str) -> str:
        """Just where OpenBower is: no sign-in in it (the key is the
        credential, and the address is stored and shown in the clear), and
        nothing after `#` or `?` (the check's path is added to the end, and
        after one of those it's no longer the page asked for)."""
        url = check_delivery_url(v.strip(), what="the address")
        parts = urlsplit(url)
        if parts.username is not None or parts.password is not None:
            raise ValueError(
                "leave the username and password out of the address; OpenBower uses the API key. "
                f"Use just its address, like {OPENBOWER_EXAMPLE_ADDRESS}"
            )
        if "#" in url or "?" in url:
            raise ValueError(f"use just OpenBower's address, like {OPENBOWER_EXAMPLE_ADDRESS}, without # or ?")
        return url.rstrip("/")

    @field_validator("api_key")
    @classmethod
    def _check_api_key(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("the API key is empty")
        return _check_key_text(v)


def _check_key_text(v: str) -> str:
    """An API key as it's pasted: no space inside, nothing but printable
    ASCII (it's sent in a header, and an invisible character from copying,
    a zero-width space, would fail every call)."""
    if any(char.isspace() for char in v):
        raise ValueError("the API key can't hold a space; check it was copied whole")
    if not (v.isascii() and v.isprintable()):
        raise ValueError(
            "the API key has a character an API key doesn't (often an invisible one from copying); copy it again"
        )
    return v


class OpenAICompatSettings(ConnectionSettingsBase):
    """A server that speaks OpenAI's API (`/v1/models`, `/v1/chat/completions`):
    OpenAI, Ollama, vLLM, LM Studio. Its address, a key when it takes one,
    the model a step uses when it names none, and how hard a reasoning model
    thinks (not sent when unset)."""

    KIND: ClassVar[ConnectionKind] = ConnectionKind.LLM
    LABEL: ClassVar[str] = "OpenAI-compatible LLM"
    SECRET_FIELDS: ClassVar[tuple[str, ...]] = ("api_key",)
    ADDRESS_FIELD: ClassVar[str] = "base_url"
    # The model a step uses when it names none.
    MODEL_FIELD: ClassVar[str] = "default_model"
    FIELD_WORDS: ClassVar[dict[str, str]] = {
        "base_url": "address",
        "api_key": "API key",
        "default_model": "default model",
        "reasoning_effort": "reasoning",
        "api": "API",
    }

    api: Literal[LLMApi.OPENAI_COMPAT] = LLMApi.OPENAI_COMPAT
    base_url: str = Field(max_length=CONNECTION_ADDRESS_MAX)
    api_key: str = Field(default="", max_length=CONNECTION_SECRET_MAX, repr=False)
    default_model: StoredStr = Field(min_length=1, max_length=CONNECTION_MODEL_MAX)
    reasoning_effort: ReasoningEffort | None = None

    @field_validator("base_url")
    @classmethod
    def _check_base_url(cls, v: str) -> str:
        """Where its API is (`/models` is added to the end): no sign-in in it
        (the key is the credential, and the address is shown in the clear),
        and nothing after `#` or `?`."""
        url = check_delivery_url(v.strip(), what="the address")
        parts = urlsplit(url)
        if parts.username is not None or parts.password is not None:
            raise ValueError("leave the username and password out of the address; put a key in API key")
        if "#" in url or "?" in url:
            raise ValueError("use just the API's address, without # or ?")
        return url.rstrip("/")

    @field_validator("api_key")
    @classmethod
    def _check_api_key(cls, v: str) -> str:
        v = v.strip()
        return _check_key_text(v) if v else v

    @field_validator("default_model")
    @classmethod
    def _check_default_model(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("pick the model steps use when they name none")
        return v


def connection_name_for(address: str, *, fallback: str) -> str:
    """The name a connection gets from its address when it's given none
    (the hand-off, a create with no name): its host, with its port when the
    address gives one (`localhost:11434`, so two servers on one machine read
    apart); `fallback` (its kind's label) when it has no host."""
    parts = urlsplit(address)
    host = parts.hostname
    if not host:
        return fallback
    if ":" in host:  # an IPv6 address, bracketed as in a URL
        host = f"[{host}]"
    try:
        port = parts.port
    except ValueError:
        port = None
    return f"{host}:{port}" if port else host


class ConnectionSettingsInput(BaseModel):
    """A connection's kind and that kind's settings, checked against its
    model: what a create, an edit and a check all send. Read-only fields an
    edit seed carries (`id`, `created_at`) are ignored."""

    kind: ConnectionKind
    settings: dict[str, Any] = Field(default_factory=dict)
    model_config = {"extra": "ignore", "hide_input_in_errors": True}


class ConnectionInput(ConnectionSettingsInput):
    """The body of a create or edit (`POST /v1/connections`, `PUT
    /v1/connections/<id>`). How many of a kind an account keeps is its
    `cardinality` (`CONNECTION_KINDS`): one OpenBower, with no name; several
    LLMs, each with a `name` (its host when a create gives none), and
    `is_default` making it the one steps use when they name none (the first
    of the kind always is). On an edit a secret sent back masked keeps the
    saved one, and `name` or `is_default` left out (null) keeps it. A name
    is stripped before its length is checked."""

    name: Annotated[StoredStr, StringConstraints(strip_whitespace=True)] | None = Field(
        default=None, max_length=CONNECTION_NAME_MAX
    )
    is_default: bool | None = None


class ConnectionCheckInput(ConnectionSettingsInput):
    """`POST /v1/connections/check`: check settings with the service without
    saving them. With `connection_id`, a secret sent back masked is that
    connection's (checking a change before it's saved)."""

    connection_id: str | None = None


class ConnectionWire(BaseModel):
    """A connection on every read, its secrets masked as `***`. `kind` is a
    known kind or, from a newer server, its plain name: a client reads every
    row, says it can't handle one it doesn't know, and refuses to edit it."""

    id: str
    # The enum first, so a known kind reads as one; anything else as text.
    kind: ConnectionKind | str = Field(union_mode="left_to_right")
    settings: dict[str, Any] = Field(default_factory=dict)
    # Empty, and false, for a kind an account keeps one of.
    name: str = ""
    is_default: bool = False
    # creator, audit/display only (account-scoped reads, not an ownership filter)
    user_id: str
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ConnectionListResponse(BaseModel):
    """`GET /v1/connections[?kind=]` -> `{"items": [...], "next_cursor": ...}`,
    newest first. `next_cursor` is opaque: send it back verbatim as `?after=`;
    null exactly when no more rows exist."""

    items: list[ConnectionWire] = Field(default_factory=list)
    next_cursor: str | None = None


class ConnectionMutationResponse(ConnectionWire):
    """Create / edit response (real and `?dry_run=true`, the check made
    either way). `id` is null on a create's dry run."""

    id: str | None = None
    dry_run: bool


class ConnectionCheckResponse(BaseModel):
    """What the service said: `ok`, else `error` in a few words (which field
    it's about in `field`), and how long the call took. `models` are the
    ones an LLM serves, for picking its default (empty for other kinds)."""

    ok: bool
    error: str | None = None
    field: str | None = None
    duration_ms: int = 0
    models: list[str] = Field(default_factory=list)


class ConnectionProblem(StrEnum):
    """Why a request that needs the account's connection of a kind can't use
    it: there's none (`connection_missing`), or its saved settings have to be
    entered again (`connection_reconnect`: a key OpenBower stopped accepting,
    one this server can't read, a row today's checks refuse)."""

    MISSING = "connection_missing"
    RECONNECT = "connection_reconnect"


class ConnectionNeededResponse(BaseModel):
    """409 from a request that needs the account's `kind` connection and
    can't use it. `detail` says what's wrong; each client says how to fix
    it (the CLI prints the `magpie connection` command), so the server's
    words name no command or page. `fields` are the settings to
    enter again (all of the kind's when it's missing); `connection_id` is
    null when there's none."""

    # Read as plain text when a newer server sends one this client doesn't
    # know (as `kind`): the client then says to upgrade rather than failing.
    error: ConnectionProblem | str = Field(union_mode="left_to_right")
    kind: ConnectionKind | str = Field(union_mode="left_to_right")
    connection_id: str | None = None
    fields: list[str] = Field(default_factory=list)
    detail: str
