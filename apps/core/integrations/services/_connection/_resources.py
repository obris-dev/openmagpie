"""The account's LLM connections as a step's resource (`LLMConnectionResources`):
the rows a filter or Extract step can name (`connection_id`), as a step
pointing at one asks of them (one by id, which ids are the account's, their
names, a lock while the step is written and one for a delete:
`common.resource_rows`, what `watches`' resource kind specs ask of each kind),
and the delete of one no step names. Its own class, so its rows (LLM
connections only) never narrow `ConnectionService`'s reads."""

from __future__ import annotations

from django.db import models

from common.resource_rows import ResourceRowsMixin
from openmagpie_schema.connections import ConnectionKind

from ...models import Connection
from ._service import ConnectionService


class LLMConnectionResources(ResourceRowsMixin[Connection]):
    """For `account_id`: its LLM connections' rows by id and their locks
    (`ResourceRowsMixin`'s), and a delete through `ConnectionService` (its
    default rule, then its secret)."""

    model = Connection

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("LLMConnectionResources needs an account_id")
        self.account_id = account_id

    def _rows(self) -> models.QuerySet[Connection]:
        return super()._rows().filter(kind=ConnectionKind.LLM.value)

    def is_last(self, connection: Connection, /) -> bool:
        """Whether it's the account's only LLM connection."""
        return not self._rows().exclude(id=connection.id).exists()

    def delete(self, connection: Connection, /) -> None:
        ConnectionService(account_id=self.account_id).delete(connection)
