"""What any command says about the account's connections: the flags that
create and edit one, how to connect a kind, the edit that fixes one refused
or failed on its settings, and the command that fixes a request refused for
want of one (409 `ConnectionNeededResponse`: the server
says what's wrong, the CLI how to fix it). Shared so `_shared.errors` and
the noun commands (`connection`, `watch connect-bower`) never import each
other."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from openmagpie_schema.connection_kinds import CONNECTION_KINDS
from openmagpie_schema.connection_refusals import (
    ConnectionNeededResponse,
    ConnectionProblem,
)
from openmagpie_schema.connections import (
    ConnectionKind,
    ConnectionSettingsBase,
)

from .upgrade import UPGRADE_HINT

# The flags that name the kind, and set its address and its secret, on
# create and edit (`--url`, not `--server`: that's magpie's own server).
KIND_FLAG = "--kind"
ADDRESS_FLAG = "--url"
SECRET_FLAG = "--key"
# A kind an account keeps several of: each one's name, and the one that's
# the default. An LLM's own settings: its default model and reasoning.
NAME_FLAG = "--name"
DEFAULT_FLAG = "--default"
MODEL_FLAG = "--model"
REASONING_FLAG = "--reasoning"
NO_REASONING_FLAG = "--no-reasoning"


def create_command(kind: ConnectionKind) -> str:
    """How to connect `kind`: the command, its key read as `create` says,
    its address unless it's preset (Slack's API), and its default model when
    its settings have one."""
    command = f"magpie connection create {KIND_FLAG} {kind}"
    if any(cls.model_fields[cls.ADDRESS_FIELD].is_required() for cls in CONNECTION_KINDS[kind].classes()):
        command += f" {ADDRESS_FLAG} <address>"
    if any(cls.MODEL_FIELD for cls in CONNECTION_KINDS[kind].classes()):
        command += f" {MODEL_FLAG} <model>"
    return command


def kind_settings(kind: ConnectionKind) -> type[ConnectionSettingsBase] | None:
    """The settings every connection of `kind` has: the kind's own, or its
    one API's while it speaks only one (None: it speaks several, and each
    connection's `api` says which)."""
    spec = CONNECTION_KINDS[kind]
    if spec.settings is not None:
        return spec.settings
    return next(iter(spec.apis.values())) if len(spec.apis) == 1 else None


def edit_fix(cls: type[ConnectionSettingsBase], connection_id: str, fields: list[str], *, has_key: bool) -> str:
    """The edit that fixes a connection refused or failed on `fields`: its
    default model -> another it serves; a secret alone -> the key again; the
    address, or none of its settings named -> the address, and the key when
    one is saved (a saved key is never sent to another server)."""
    command = f"magpie connection edit {connection_id}"
    if cls.MODEL_FIELD is not None and cls.MODEL_FIELD in fields:
        return f"Pick a model it serves: `{command} {MODEL_FLAG} <model>`."
    if cls.ADDRESS_FIELD not in fields and any(field in cls.SECRET_FIELDS for field in fields):
        return f"Enter it again: `{command} {SECRET_FLAG}`."
    key = f" {SECRET_FLAG}" if has_key else ""
    return f"Enter it again: `{command} {ADDRESS_FLAG} <address>{key}`."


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
    if refusal.error == ConnectionProblem.MISSING or refusal.connection_id is None:
        return f"Connect it: `{create_command(refusal.kind)}`."
    cls = kind_settings(refusal.kind)
    if cls is None:  # a kind of several APIs: the edit asks for what's needed
        return f"Enter it again: `magpie connection edit {refusal.connection_id}`."
    # The refusal doesn't say whether a key is saved: the key is asked for
    # when the kind needs one (a new address always takes it again).
    has_key = cls.model_fields[cls.SECRET_FIELDS[0]].is_required()
    return edit_fix(cls, refusal.connection_id, refusal.fields, has_key=has_key)
