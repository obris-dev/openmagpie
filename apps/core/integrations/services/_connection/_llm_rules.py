"""The rules an account's LLM connections (`LLM_KINDS`) are written by,
beside the one-of-each-kind rule every other kind keeps: each is named, no
two alike; one is the default, the first the account adds or the one it
last made the default (which clears the other in the same write); the
default can't be unset, only replaced, nor deleted while others are left.
Other kinds take no name and are never a default. `ConnectionService`
applies them; the rows are its own (`_rows`, the account's LLM connections)."""

from __future__ import annotations

from collections.abc import Callable

from django.db import models
from django.utils import timezone

from openmagpie_schema.connections import LLM_KINDS, ConnectionKind, settings_class

from ...models import Connection
from .._errors import ConnectionRefused

NAME_FIELD = "name"
DEFAULT_FIELD = "is_default"
LLM_KIND_VALUES = [kind.value for kind in LLM_KINDS]

NAME_NEEDED = "Name it, so steps can tell it from the account's other LLM connections."
NAME_TAKEN = "There's already an LLM connection named {name}. Pick another name."
NAME_TAKEN_MEANWHILE = "Another LLM connection was saved with this name meanwhile. Pick another."
NO_NAME = "A {label} connection has no name."
NO_DEFAULT = "A {label} connection can't be a default."
KEEP_A_DEFAULT = "To change the default, make another connection the default."
DELETE_DEFAULT = "This is the default connection. Make another connection the default first, then delete this one."


class LLMConnectionRules:
    """The rules over one account's LLM connections, `rows` their queryset."""

    def __init__(self, rows: Callable[[], models.QuerySet[Connection]]) -> None:
        self._rows = rows

    def name_for(self, kind: ConnectionKind, name: str | None, *, prior: Connection | None) -> str:
        """The name a write leaves: an LLM connection's, which it needs and
        no other of the account's has (None on an edit keeps it); none for
        another kind."""
        if kind not in LLM_KINDS:
            if name:
                raise ConnectionRefused(NO_NAME.format(label=settings_class(kind).LABEL), NAME_FIELD)
            return ""
        if name is None and prior is not None:
            return prior.name
        if not name:
            raise ConnectionRefused(NAME_NEEDED, NAME_FIELD)
        others = self._rows().filter(name=name)
        if prior is not None:
            others = others.exclude(id=prior.id)
        if others.exists():
            raise ConnectionRefused(NAME_TAKEN.format(name=name), NAME_FIELD)
        return name

    def default_for(self, kind: ConnectionKind, is_default: bool | None) -> bool:
        """Whether a new connection is the default: as asked, or, for an LLM
        connection that doesn't say, when the account has none yet."""
        self.refuse_default(kind, is_default)
        if kind in LLM_KINDS and is_default is None:
            return not self._rows().filter(is_default=True).exists()
        return bool(is_default)

    @staticmethod
    def refuse_default(kind: ConnectionKind, is_default: bool | None) -> None:
        if is_default and kind not in LLM_KINDS:
            raise ConnectionRefused(NO_DEFAULT.format(label=settings_class(kind).LABEL), DEFAULT_FIELD)

    def refuse_edit(self, connection: Connection, is_default: bool | None) -> None:
        """An edit that unsets the default, or makes another kind one."""
        self.refuse_default(ConnectionKind(connection.kind), is_default)
        if is_default is False and connection.is_default:
            raise ConnectionRefused(KEEP_A_DEFAULT, DEFAULT_FIELD)

    def refuse_delete(self, connection: Connection) -> None:
        """The default, while the account has other LLM connections."""
        if connection.is_default and self._rows().exclude(id=connection.id).exists():
            raise ConnectionRefused(DELETE_DEFAULT, DEFAULT_FIELD)

    def clear_default(self, *, except_id: str | None) -> None:
        """No LLM connection but `except_id` is the default; one cleared
        reads as changed to an edit that read it before (`updated_at`)."""
        rows = self._rows().filter(is_default=True)
        if except_id is not None:
            rows = rows.exclude(id=except_id)
        rows.update(is_default=False, updated_at=timezone.now())
