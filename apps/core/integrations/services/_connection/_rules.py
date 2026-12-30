"""The rules over how many connections of a kind an account keeps, its
`cardinality` (`CONNECTION_KINDS`), all in one place. A kind kept one of
(OpenBower's): one per account, with no name. A kind kept several of (an LLM's,
a Slack workspace's): each named, no two alike, up to its `limit`. Of one that keeps a default
(`keeps_a_default`, an LLM's), one is the default, the first the account
adds or the one it last made the default; the default can't be unset, only
replaced, nor deleted while others are left. Read-only: `ConnectionService`
applies them and writes the rows (`rows(kind)`, the account's of a kind)."""

from __future__ import annotations

from collections.abc import Callable

from django.db import models

from openmagpie_schema.connection_kinds import keeps_a_default, keeps_several, kind_label, kind_limit
from openmagpie_schema.connections import CONNECTION_NAME_MAX, ConnectionKind, connection_name_for

from ...models import Connection
from .._errors import (
    AT_LIMIT,
    DELETE_DEFAULT,
    KEEP_A_DEFAULT,
    NAME_NEEDED,
    NAME_TAKEN,
    NO_DEFAULT,
    NO_NAME,
    ConnectionDefaultTaken,
    ConnectionDeleteRefused,
    ConnectionRefused,
)

KIND_FIELD = "kind"
NAME_FIELD = "name"
DEFAULT_FIELD = "is_default"

# How many numbered names a default name tries before the save refuses it.
_FREE_NAME_TRIES = 20


class ConnectionRules:
    """The rules over one account's connections by kind; `rows(kind)` is
    its queryset of them."""

    def __init__(self, rows: Callable[[ConnectionKind], models.QuerySet[Connection]]) -> None:
        self._rows = rows

    def refuse_create(self, kind: ConnectionKind, is_default: bool | None) -> None:
        """A create the account's connections of `kind` leave no room for:
        a second of a kind kept one of, one past the kind's `limit` (checked
        before the service is called, so two creates at once can pass it
        together), or a default asked of a kind that keeps none."""
        self.refuse_default(kind, is_default)
        if not keeps_several(kind):
            if self._rows(kind).exists():
                raise already_connected(kind)
            return
        limit = kind_limit(kind)
        if limit is not None and self._rows(kind).count() >= limit:
            raise ConnectionRefused(AT_LIMIT.format(limit=limit, label=kind_label(kind)), KIND_FIELD)

    def seed_name(self, kind: ConnectionKind, address: str) -> str:
        """The name of a connection the server hands an account: none for a
        kind kept one of, else its `address`'s host, free."""
        return (
            self.free_name(kind, connection_name_for(address, fallback=kind_label(kind))) if keeps_several(kind) else ""
        )

    def taken_meanwhile(self, connection: Connection) -> ConnectionRefused | ConnectionDefaultTaken:
        """Which unique key a write the database refused ran into, read
        again now that the other write is in: the kind (one kept one of), a
        name (as the name check refuses it), else the one default."""
        kind = ConnectionKind(connection.kind)
        if not keeps_several(kind):
            return already_connected(kind)
        except_id = str(connection.id) if connection.id else None
        return self.name_taken(kind, connection.name, except_id=except_id) or ConnectionDefaultTaken()

    def name_for(
        self,
        kind: ConnectionKind,
        name: str | None,
        *,
        prior: Connection | None,
        address: str,
        service_name: str | None = None,
    ) -> str:
        """The name a write leaves: one a kind kept several of needs, and no
        other of the account's of that kind has; none for another kind. Left
        out (None), an edit keeps its name and a create is named for what its
        service calls it when its check said (`service_name`, a Slack
        workspace's name), else for its `address`'s host (`free_name`)."""
        label = kind_label(kind)
        if not keeps_several(kind):
            if name:
                raise ConnectionRefused(NO_NAME.format(label=label), NAME_FIELD)
            return ""
        if name is None:
            return (
                prior.name
                if prior is not None
                else self.free_name(kind, service_name or connection_name_for(address, fallback=kind_label(kind)))
            )
        if not name:
            raise ConnectionRefused(NAME_NEEDED.format(label=label), NAME_FIELD)
        if refused := self.name_taken(kind, name, except_id=None if prior is None else str(prior.id)):
            raise refused
        return name

    def free_name(self, kind: ConnectionKind, name: str) -> str:
        """`name`, or the first numbered one none of the account's of `kind`
        has (`localhost 2`), so a name given by default doesn't collide. All
        taken: `name`, which the save then refuses."""
        taken = set(self._rows(kind).filter(name__startswith=name).values_list("name", flat=True))
        candidates = [name, *(_numbered(name, number) for number in range(2, _FREE_NAME_TRIES + 2))]
        return next((candidate for candidate in candidates if candidate not in taken), name)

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
        another kind (`refuse_create` refuses asking)."""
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
            raise ConnectionDeleteRefused(DELETE_DEFAULT)


def _numbered(name: str, number: int) -> str:
    """`name` with ` <number>` after it, cut to fit the name's limit."""
    suffix = f" {number}"
    return name[: CONNECTION_NAME_MAX - len(suffix)].rstrip() + suffix


def already_connected(kind: ConnectionKind) -> ConnectionRefused:
    return ConnectionRefused(f"{kind_label(kind)} is already connected: edit that connection instead", KIND_FIELD)
