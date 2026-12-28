"""The rules a kind an account keeps several of (`keeps_several`) is written
by, beside the one-of-each rule a kind kept one of follows: each is named,
no two alike. Of a kind that keeps a default (`keeps_a_default`, an LLM's),
one is the default, the first the account adds or the one it last made the
default; the default can't be unset, only replaced, nor deleted while
others are left. A kind kept one of takes no name, and only a kind that
keeps a default has one. Read-only:
`ConnectionService` applies them and writes the rows (`rows(kind)`, the
account's of a kind)."""

from __future__ import annotations

from collections.abc import Callable

from django.db import models

from openmagpie_schema.connection_kinds import keeps_a_default, keeps_several, kind_label
from openmagpie_schema.connections import ConnectionKind

from ...models import Connection
from .._errors import ConnectionRefused

NAME_FIELD = "name"
DEFAULT_FIELD = "is_default"

NAME_NEEDED = "Name it, so steps can tell it from the account's other {label} connections."
NAME_TAKEN = "There's already an {label} connection named {name}. Pick another name."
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
        if refused := self.name_taken(kind, name, except_id=None if prior is None else str(prior.id)):
            raise refused
        return name

    def name_taken(self, kind: ConnectionKind, name: str, *, except_id: str | None) -> ConnectionRefused | None:
        """The refusal when another of the account's connections of `kind`
        has `name`, else None (after a refused write, which key it was)."""
        others = self._rows(kind).filter(name=name)
        if except_id is not None:
            others = others.exclude(id=except_id)
        if others.exists():
            return ConnectionRefused(NAME_TAKEN.format(label=kind_label(kind), name=name), NAME_FIELD)
        return None

    def default_for(self, kind: ConnectionKind, is_default: bool | None) -> bool:
        """Whether a new connection is the default: of a kind that keeps a
        default, always when the account has none yet (whatever was asked,
        so an account with some always has one), else as asked; never for
        another kind."""
        self.refuse_default(kind, is_default)
        if keeps_a_default(kind):
            return bool(is_default) or not self._rows(kind).filter(is_default=True).exists()
        return bool(is_default)

    @staticmethod
    def refuse_default(kind: ConnectionKind, is_default: bool | None) -> None:
        if is_default and not keeps_a_default(kind):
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
