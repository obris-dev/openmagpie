"""The rules a kind an account keeps several of (`keeps_several`, an LLM's)
is written by, beside the one-of-each rule every other kind keeps: each is
named, no two alike; one is the default, the first the account adds or the
one it last made the default (which clears the other in the same write); the
default can't be unset, only replaced, nor deleted while others are left.
Another kind takes no name and is never a default. `ConnectionService`
applies them; the rows are its own (`rows(kind)`, the account's of a kind)."""

from __future__ import annotations

from collections.abc import Callable

from django.db import models
from django.utils import timezone

from openmagpie_schema.connection_kinds import keeps_several, kind_label
from openmagpie_schema.connections import ConnectionKind

from ...models import Connection
from .._errors import ConnectionRefused

NAME_FIELD = "name"
DEFAULT_FIELD = "is_default"

NAME_NEEDED = "Name it, so steps can tell it from the account's other {label} connections."
NAME_TAKEN = "There's already an {label} connection named {name}. Pick another name."
NAME_TAKEN_MEANWHILE = "Another {label} connection was saved with this name meanwhile. Pick another."
NO_NAME = "{label} connections have no name."
NO_DEFAULT = "{label} connections have no default."
KEEP_A_DEFAULT = "To change the default, make another connection the default."
DELETE_DEFAULT = "This is the default connection. Make another connection the default first, then delete this one."


class SeveralConnectionRules:
    """The rules over one account's connections of a kind it keeps several
    of; `rows(kind)` is its queryset of them."""

    def __init__(self, rows: Callable[[ConnectionKind], models.QuerySet[Connection]]) -> None:
        self._rows = rows

    def name_for(self, kind: ConnectionKind, name: str | None, *, prior: Connection | None) -> str:
        """The name a write leaves: one a kind kept several of needs, and no
        other of the account's of that kind has (None on an edit keeps it);
        none for another kind."""
        label = kind_label(kind)
        if not keeps_several(kind):
            if name:
                raise ConnectionRefused(NO_NAME.format(label=label), NAME_FIELD)
            return ""
        if name is None and prior is not None:
            return prior.name
        if not name:
            raise ConnectionRefused(NAME_NEEDED.format(label=label), NAME_FIELD)
        others = self._rows(kind).filter(name=name)
        if prior is not None:
            others = others.exclude(id=prior.id)
        if others.exists():
            raise ConnectionRefused(NAME_TAKEN.format(label=label, name=name), NAME_FIELD)
        return name

    def default_for(self, kind: ConnectionKind, is_default: bool | None) -> bool:
        """Whether a new connection is the default: as asked, or, for a kind
        kept several of that doesn't say, when the account has none yet."""
        self.refuse_default(kind, is_default)
        if keeps_several(kind) and is_default is None:
            return not self._rows(kind).filter(is_default=True).exists()
        return bool(is_default)

    @staticmethod
    def refuse_default(kind: ConnectionKind, is_default: bool | None) -> None:
        if is_default and not keeps_several(kind):
            raise ConnectionRefused(NO_DEFAULT.format(label=kind_label(kind)), DEFAULT_FIELD)

    def refuse_edit(self, connection: Connection, is_default: bool | None) -> None:
        """An edit that unsets the default, or makes another kind one."""
        self.refuse_default(ConnectionKind(connection.kind), is_default)
        if is_default is False and connection.is_default:
            raise ConnectionRefused(KEEP_A_DEFAULT, DEFAULT_FIELD)

    def refuse_delete(self, connection: Connection) -> None:
        """The default, while the account has others of its kind."""
        kind = ConnectionKind(connection.kind)
        if connection.is_default and self._rows(kind).exclude(id=connection.id).exists():
            raise ConnectionRefused(DELETE_DEFAULT, DEFAULT_FIELD)

    def clear_default(self, kind: ConnectionKind, *, except_id: str | None) -> None:
        """No connection of `kind` but `except_id` is the default; one cleared
        reads as changed to an edit that read it before (`updated_at`)."""
        rows = self._rows(kind).filter(is_default=True)
        if except_id is not None:
            rows = rows.exclude(id=except_id)
        rows.update(is_default=False, updated_at=timezone.now())

    @staticmethod
    def taken_meanwhile(kind: ConnectionKind) -> ConnectionRefused:
        return ConnectionRefused(NAME_TAKEN_MEANWHILE.format(label=kind_label(kind)), NAME_FIELD)
