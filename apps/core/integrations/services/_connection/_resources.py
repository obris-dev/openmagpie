"""The account's connections of one kind as a step's resource
(`ConnectionResources`): the rows a step can name (an LLM step's or a Slack
step's `connection_id`), as a step pointing at one asks of them (one by id,
which ids are the account's, their names, a lock while the step is written
and one for a delete: `common.resource_rows`, what `watches`' resource kind
specs ask of each kind), and the delete of one no step names. Its own class,
so its rows (that kind only) never narrow `ConnectionService`'s reads."""

from __future__ import annotations

from django.db import models

from common.resource_rows import ResourceRowsMixin
from openmagpie_schema.connection_kinds import step_resource_kind
from openmagpie_schema.connections import ConnectionKind

from ...models import Connection
from ._service import ConnectionService


class ConnectionResources(ResourceRowsMixin[Connection]):
    """For `account_id`: its `kind` connections' rows by id and their locks
    (`ResourceRowsMixin`'s), and a delete through `ConnectionService` (its
    default rule, then its secret). `kind` is one a step names
    (`CONNECTION_KINDS`' `step_resource`)."""

    model = Connection

    def __init__(self, *, account_id: str, kind: ConnectionKind) -> None:
        if not account_id:
            raise ValueError("ConnectionResources needs an account_id")
        if step_resource_kind(kind) is None:
            raise ValueError(f"no step names a {kind} connection")
        self.account_id = account_id
        self.kind = kind

    def _rows(self) -> models.QuerySet[Connection]:
        return super()._rows().filter(kind=self.kind.value)

    def is_last(self, connection: Connection, /) -> bool:
        """Whether it's the account's only connection of its kind."""
        return not self._rows().exclude(id=connection.id).exists()

    def delete(self, connection: Connection, /) -> None:
        ConnectionService(account_id=self.account_id).delete(connection)
