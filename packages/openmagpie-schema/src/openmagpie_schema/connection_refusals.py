"""What the server answers when it refuses a request over the account's
connections, each told apart by its code: a request that needs a connection
it can't use, and a delete of the default while others are left (one a
step uses is refused as any resource is: `resource_refusals`)."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from .connections import ConnectionKind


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


class ConnectionDefaultDeleteRefusedResponse(BaseModel):
    """`DELETE /v1/connections/{id}` refused (409) for the default of a kind
    an account keeps several of while others are left: make another one the
    default first. Coded apart from a delete that lost a race (also 409)."""

    error: Literal["default_delete_refused"] = "default_delete_refused"
    detail: str
