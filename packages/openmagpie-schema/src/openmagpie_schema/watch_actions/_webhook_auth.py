"""How a webhook authenticates to its receiver: its `auth`, one of three
kinds (`WebhookAuthKind`), each sent as one header the server builds.

- `bearer`: `Authorization: Bearer <token>`.
- `basic`: `Authorization: Basic <base64(username:password)>` (RFC 7617).
- `api_key`: `<header>: <key>`, the header the receiver names (`X-API-Key`,
  or `Authorization` for a key sent with no scheme).

Each kind's secret (the token, the password, the key) is masked on read and
kept when sent back masked on an edit, like a webhook's URL and headers
(`_secrets`); the username and the header name are shown.
"""

from __future__ import annotations

import base64
import re
from typing import Annotated, Any, ClassVar, Literal, Self

from pydantic import BaseModel, Field, field_validator

from openmagpie_schema.watch_enums import WebhookAuthKind

from ..masking import REDACTED, SecretNotKeptError

AUTHORIZATION = "Authorization"

# A header name the HTTP client takes (an RFC 9110 token). On the field too,
# so the contract carries it.
HEADER_NAME_PATTERN = r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$"

# Headers that shape the request itself (its framing, its host, its
# connection): a key sent as one would break or redirect the request, so an
# API key's header can't be one (lowercase, as header names compare).
RESERVED_HEADERS = frozenset(
    {
        "host",
        "content-length",
        "content-type",
        "transfer-encoding",
        "connection",
        "keep-alive",
        "te",
        "trailer",
        "upgrade",
        "expect",
    }
)

# Each check runs before the field's own constraints (`min_length`, the
# pattern), which the contract carries: a value is refused in these words,
# not pydantic's. One that isn't text is left to the type check.


def _sendable(value: str, what: str, *, trim: bool = True) -> str:
    """`value` (trimmed, unless `trim` is off: a password's spaces are its
    own), refused when blank or holding a control character (a line break
    would split the header). The message never echoes it."""
    if not value.strip():
        raise ValueError(f"{what} is empty")
    if trim:
        value = value.strip()
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in value):
        raise ValueError(f"{what} has a line break or another control character")
    return value


def _header_safe(value: str, what: str) -> str:
    """`value` as `_sendable`, and printable ASCII: it's sent in a header as
    it is, and the HTTP client sends only ASCII there (Basic's value is
    encoded, so it takes any text)."""
    value = _sendable(value, what)
    if not value.isascii():
        raise ValueError(f"{what} can only have plain ASCII characters (no accents or emoji)")
    return value


class _AuthBase(BaseModel):
    """One kind of auth: the header it's sent as, and its one secret value."""

    # The field holding the secret, masked on read and kept on an edit.
    SECRET_FIELD: ClassVar[str]

    kind: WebhookAuthKind

    # Ignore, not forbid: a field a later release adds to a kind must not make
    # every CLI released before it fail to read the whole watch (the models
    # are vendored into the CLI), as for `StepOutput`. A new KIND still does:
    # release the CLI before a server that writes one (apps/core/AGENTS.md).
    # A refusal never carries what was sent (`hide_input_in_errors`): it's a
    # token, password or key, and an error's text can reach a log.
    model_config = {"extra": "ignore", "hide_input_in_errors": True}

    def header_name(self) -> str:
        return AUTHORIZATION

    def header_value(self) -> str:
        raise NotImplementedError(f"{type(self).__name__} doesn't build its header")

    def headers_for(self, body: bytes) -> dict[str, str]:
        """The headers a send of `body` carries for this auth: its one
        header. A kind that signs the body would read it; these don't."""
        del body
        return {self.header_name(): self.header_value()}

    def secret_value(self) -> str:
        return getattr(self, self.SECRET_FIELD)

    def secret_path(self) -> str:
        """Where the secret sits in a config: `auth.<kind>.<field>`, the path
        a refusal of it is reported under."""
        return f"auth.{WebhookAuthKind(self.kind).value}.{self.SECRET_FIELD}"

    def redacted(self) -> dict[str, str]:
        return {**self.model_dump(mode="json"), self.SECRET_FIELD: REDACTED}

    def restored(self, prior: _AuthBase | None) -> Self:
        """This auth with its secret taken from `prior` when sent back masked;
        a masked secret with no saved one of the same kind is refused."""
        if self.secret_value() != REDACTED:
            return self
        if prior is None or prior.kind != self.kind:
            raise SecretNotKeptError(f"the {self.SECRET_FIELD} can't be {REDACTED}", self.secret_path())
        return self.model_copy(update={self.SECRET_FIELD: prior.secret_value()})


class BearerAuth(_AuthBase):
    SECRET_FIELD: ClassVar[str] = "token"

    kind: Literal[WebhookAuthKind.BEARER]
    token: str = Field(min_length=1)

    @field_validator("token", mode="before")
    @classmethod
    def _check_token(cls, v: Any) -> Any:
        """The token alone: `Bearer` is added when it's sent."""
        if not isinstance(v, str):
            return v
        v = _header_safe(v, "the token")
        if v.split(maxsplit=1)[0].lower() == "bearer":
            raise ValueError('the token starts with "Bearer": remove it')
        return v

    def header_value(self) -> str:
        return f"Bearer {self.token}"


class BasicAuth(_AuthBase):
    SECRET_FIELD: ClassVar[str] = "password"

    kind: Literal[WebhookAuthKind.BASIC]
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)

    @field_validator("username", mode="before")
    @classmethod
    def _check_username(cls, v: Any) -> Any:
        if not isinstance(v, str):
            return v
        v = _sendable(v, "the username")
        if ":" in v:
            raise ValueError("the username can't have a colon")
        return v

    @field_validator("password", mode="before")
    @classmethod
    def _check_password(cls, v: Any) -> Any:
        return _sendable(v, "the password", trim=False) if isinstance(v, str) else v

    def header_value(self) -> str:
        encoded = base64.b64encode(f"{self.username}:{self.password}".encode()).decode("ascii")
        return f"Basic {encoded}"


class ApiKeyAuth(_AuthBase):
    SECRET_FIELD: ClassVar[str] = "key"

    kind: Literal[WebhookAuthKind.API_KEY]
    header: str = Field(pattern=HEADER_NAME_PATTERN)
    key: str = Field(min_length=1)

    @field_validator("header", mode="before")
    @classmethod
    def _check_header(cls, v: Any) -> Any:
        if not isinstance(v, str):
            return v
        v = v.strip()
        if not re.fullmatch(HEADER_NAME_PATTERN, v):
            raise ValueError("the header name can't be empty or have spaces or marks like : / ( )")
        if v.lower() in RESERVED_HEADERS:
            raise ValueError(f"{v} can't be used as the header name")
        return v

    @field_validator("key", mode="before")
    @classmethod
    def _check_key(cls, v: Any) -> Any:
        return _header_safe(v, "the key") if isinstance(v, str) else v

    def header_name(self) -> str:
        return self.header

    def header_value(self) -> str:
        return self.key


WebhookAuth = Annotated[BearerAuth | BasicAuth | ApiKeyAuth, Field(discriminator="kind")]
