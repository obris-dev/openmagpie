"""What any command says about the account's connections: the flags that
create and edit one, how to connect a kind, and the command that fixes a
request refused for want of one (409 `ConnectionNeededResponse`: the server
says what's wrong, the CLI how to fix it). Shared so `_shared.errors` and
the noun commands (`connection`, `watch connect-bower`) never import each
other."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from openmagpie_schema.connection_kinds import CONNECTION_KINDS
from openmagpie_schema.connections import ConnectionKind, ConnectionNeededResponse, ConnectionProblem

from .upgrade import UPGRADE_HINT

# The flags that name the kind, and set its address and its secret, on
# create and edit (`--url`, not `--server`: that's magpie's own server).
KIND_FLAG = "--kind"
ADDRESS_FLAG = "--url"
SECRET_FLAG = "--key"


def create_command(kind: str) -> str:
    """How to connect `kind`: the command, its key read as `create` says."""
    return f"magpie connection create {KIND_FLAG} {kind} {ADDRESS_FLAG} <address>"


# Every `ConnectionNeededResponse.error`, a newer server's too, starts so.
_CONNECTION_PROBLEM_PREFIX = "connection_"


def connection_fix(body: Any) -> str | None:
    """The command that fixes a request refused for want of the account's
    connection, or None for any other body (one whose `error` isn't a
    connection problem's). A kind or a problem this version doesn't know:
    upgrade."""
    error = body.get("error") if isinstance(body, dict) else None
    if not isinstance(error, str) or not error.startswith(_CONNECTION_PROBLEM_PREFIX):
        return None
    try:
        refusal = ConnectionNeededResponse.model_validate(body)
    except ValidationError:
        return None
    if not isinstance(refusal.kind, ConnectionKind) or not isinstance(refusal.error, ConnectionProblem):
        return UPGRADE_HINT
    cls = CONNECTION_KINDS[refusal.kind].settings
    if refusal.error == ConnectionProblem.MISSING or refusal.connection_id is None:
        # A kind of several APIs (an LLM) can't be created with this magpie: the server's words stand.
        return f"Connect it: `{create_command(refusal.kind)}`." if cls is not None else None
    if cls is None:  # a kind of several APIs: the edit asks for what's needed
        return f"Enter it again: `magpie connection edit {refusal.connection_id}`."
    # A new address always takes the key again (it's never sent somewhere
    # new), and a refusal naming none of the kind's settings asks for both.
    asks_address = cls.ADDRESS_FIELD in refusal.fields
    asks_secret = asks_address or any(field in cls.SECRET_FIELDS for field in refusal.fields)
    flags = [f"{ADDRESS_FLAG} <address>"] if asks_address or not asks_secret else []
    flags.append(SECRET_FLAG)
    return f"Enter it again: `magpie connection edit {refusal.connection_id} {' '.join(flags)}`."
