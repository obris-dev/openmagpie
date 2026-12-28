"""A connection of a kind this magpie doesn't know (a newer server's): read
and listed as its plain name, said, never hidden; refused on an edit or a
check, which need the kind's settings. So is a connection of a known kind
that a newer server gave a setting this version doesn't know, or a kind with
more than one secret (this version sets one). Each refusal ends with the
upgrade hint. The flags and the 409 fix command are `_shared.connections`."""

from __future__ import annotations

from collections.abc import Iterable
from typing import NoReturn

import typer

from openmagpie_schema.connection_kinds import UnknownApiError, kind_label, settings_class
from openmagpie_schema.connections import ConnectionKind, ConnectionSettingsBase

from ... import console
from ...api.connection import ConnectionMutationResponse, ConnectionWire
from .._shared.upgrade import UPGRADE_HINT

type AnyConnection = ConnectionWire | ConnectionMutationResponse

# Where `create` / `edit --key` read a kind's secret from before a hidden
# prompt (after piped stdin).
SECRET_ENV_VARS: dict[ConnectionKind, str] = {ConnectionKind.OPENBOWER: "OPENBOWER_API_KEY"}


def known_kind(connection: AnyConnection) -> ConnectionKind | None:
    return connection.kind if isinstance(connection.kind, ConnectionKind) else None


def label(connection: AnyConnection) -> str:
    """How a connection is called: its kind's label ("OpenBower"), or a newer
    kind's plain name; an account has one of each kind."""
    kind = known_kind(connection)
    return kind_label(kind) if kind is not None else str(connection.kind)


def newer_kind(connection: AnyConnection) -> str:
    return (
        f"This magpie doesn't know connection {connection.id}'s kind ({connection.kind}): it's newer than this version."
    )


def say_newer_kinds(connections: Iterable[AnyConnection]) -> None:
    """Under a read: each connection of a kind this version doesn't know,
    then the hint once."""
    newer = [connection for connection in connections if known_kind(connection) is None]
    for connection in newer:
        console.warn(newer_kind(connection))
    if newer:
        console.hint(UPGRADE_HINT)


def settings_class_or_refuse(connection: AnyConnection, verb: str) -> type[ConnectionSettingsBase]:
    """The kind's settings, or refused (before anything is read or sent) for
    a kind this version doesn't know, a setting it doesn't know, or a kind
    with more than one secret."""
    kind = known_kind(connection)
    if kind is None:
        refuse(f"Can't {verb} connection {connection.id}: its kind ({connection.kind}) is newer than this magpie.")
    try:
        cls = settings_class_or_refuse_kind(kind, connection.settings)
    except UnknownApiError:
        refuse(f"Can't {verb} connection {connection.id}: the API it speaks is newer than this magpie.")
    if unknown := sorted(set(connection.settings) - set(cls.model_fields)):
        refuse(
            f"Can't {verb} connection {connection.id}: it has settings this magpie doesn't know "
            f"({', '.join(unknown)}), so saving would drop them."
        )
    return cls


def settings_class_or_refuse_kind(
    kind: ConnectionKind, settings: dict[str, object] | None = None
) -> type[ConnectionSettingsBase]:
    """A known kind's settings (for a kind of several APIs, the one
    `settings` names; raises `UnknownApiError` when they name none), refused
    when it has more than one secret: this version reads one key (`--key`)."""
    cls = settings_class(kind, settings)
    if len(cls.SECRET_FIELDS) != 1:
        refuse(f"This magpie can't set {cls.LABEL}'s secrets ({', '.join(cls.SECRET_FIELDS)}).")
    return cls


def refuse(message: str) -> NoReturn:
    console.error(message)
    console.hint(UPGRADE_HINT)
    raise typer.Exit(code=1)
