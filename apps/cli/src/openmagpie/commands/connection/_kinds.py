"""A connection of a kind this magpie doesn't know (a newer server's): read
and listed as its plain name, said, never hidden; refused on an edit, and on
a check of a server older than Check now (which sends the settings), as
both need the kind's settings. So is a connection of a known kind that a
newer server gave a setting this version doesn't know, or a kind with more
than one secret (this version sets one). Each refusal ends with the upgrade
hint. The flags and the fix commands are `_shared.connections`; the flags a
kind takes beyond its address and key, `_flags`."""

from __future__ import annotations

from collections.abc import Iterable
from typing import NoReturn

import typer

from openmagpie_schema.connection_kinds import UnknownApiError, kind_label, settings_class
from openmagpie_schema.connections import ConnectionKind, ConnectionSettingsBase
from openmagpie_schema.masking import REDACTED

from ... import console
from ...api.connection import ConnectionMutationResponse, ConnectionWire
from .._shared.connections import kind_settings
from .._shared.upgrade import UPGRADE_HINT

type AnyConnection = ConnectionWire | ConnectionMutationResponse

# Where `create` / `edit --key` read a kind's secret from before a hidden
# prompt (after piped stdin). Only a kind an account keeps one of has one: a
# variable shared by several connections (an LLM's) would send one server's key
# to another, so theirs come only from a pipe or the prompt.
SECRET_ENV_VARS: dict[ConnectionKind, str] = {
    ConnectionKind.OPENBOWER: "OPENBOWER_API_KEY",
}


def address_is_preset(cls: type[ConnectionSettingsBase]) -> bool:
    """Whether its address has a default (Slack's API), so it's never asked
    for: given only with --url."""
    return not cls.model_fields[cls.ADDRESS_FIELD].is_required()


def secret_prompt(cls: type[ConnectionSettingsBase]) -> str:
    """What the hidden prompt asks for: "OpenBower API key", "Slack bot token"."""
    return f"{cls.LABEL} {cls.FIELD_WORDS[cls.SECRET_FIELDS[0]]}"


def known_kind(connection: AnyConnection) -> ConnectionKind | None:
    return connection.kind if isinstance(connection.kind, ConnectionKind) else None


def label(connection: AnyConnection) -> str:
    """How a connection is called: its kind's label ("OpenBower") or a newer
    kind's plain name, then its own name for a kind an account keeps
    several of ("LLM home")."""
    kind = known_kind(connection)
    called = kind_label(kind) if kind is not None else str(connection.kind)
    return f"{called} {connection.name}" if connection.name else called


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


def settings_class_of(connection: AnyConnection) -> type[ConnectionSettingsBase] | None:
    """A connection's settings, or None for a kind or an API this magpie
    doesn't know (for a command that sends none, so needs no refusal)."""
    kind = known_kind(connection)
    if kind is None:
        return None
    try:
        return settings_class(kind, connection.settings)
    except UnknownApiError:
        return None


def has_saved_key(connection: AnyConnection, cls: type[ConnectionSettingsBase]) -> bool:
    """Whether a key is saved (it reads back masked); one left empty, an
    LLM that takes none, reads back empty."""
    return connection.settings.get(cls.SECRET_FIELDS[0]) == REDACTED


def creatable(kind: ConnectionKind) -> type[ConnectionSettingsBase]:
    """The settings a new connection of `kind` is made with: its own, or,
    for a kind of several APIs, the one it speaks while it speaks only one
    (no API to choose until a second exists, and with it an --api flag)."""
    cls = kind_settings(kind)
    if cls is None:
        refuse(f"This magpie can't choose which API {kind_label(kind)} connections speak.")
    return _one_secret_or_refuse(cls)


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
    return _one_secret_or_refuse(settings_class(kind, settings))


def _one_secret_or_refuse(cls: type[ConnectionSettingsBase]) -> type[ConnectionSettingsBase]:
    if len(cls.SECRET_FIELDS) != 1:
        refuse(f"This magpie can't set {cls.LABEL}'s secrets ({', '.join(cls.SECRET_FIELDS)}).")
    return cls


def refuse(message: str) -> NoReturn:
    console.error(message)
    console.hint(UPGRADE_HINT)
    raise typer.Exit(code=1)
