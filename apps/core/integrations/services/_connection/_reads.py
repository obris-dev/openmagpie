"""An account's connections as read: by id or kind, its LLM connections
and their default, a row's settings masked for every read, and, the one
place a row's secrets are opened (through the vault), a connection ready to
call its service with (`usable`). `ConnectionService` adds the writes."""

from __future__ import annotations

import builtins
import json
from collections.abc import Sequence
from functools import cached_property
from typing import NamedTuple

from django.db import models
from pydantic import ValidationError

from common.resource_rows import ResourceRowsMixin
from common.safe_http import outbound_block_reason
from openmagpie_schema.connections import LLM_KINDS, ConnectionKind, ConnectionSettingsBase, settings_class
from openmagpie_schema.masking import REDACTED
from vault.box import SecretsUnreadable
from vault.models import Secret
from vault.owners import SecretOwnerKind
from vault.services import SecretService

from ...models import Connection
from .._errors import ConnectionNeeded
from ._llm_rules import LLM_KIND_VALUES

# What holds a connection's secret, as the vault records it.
SECRET_OWNER_KIND = SecretOwnerKind.CONNECTION


class UsableConnection(NamedTuple):
    """The account's connection of a kind, with its secrets opened: what a
    call to its service needs."""

    connection_id: str
    settings: ConnectionSettingsBase


class ConnectionReads(ResourceRowsMixin[Connection]):
    """Connections of one account, read. Its rows by id, and the locks a
    step pointing at one takes, are `ResourceRowsMixin`'s, over its LLM
    connections only (what a step can point at)."""

    model = Connection

    class Global:
        """Across accounts: what the vault's sweep asks."""

        @staticmethod
        def default_llm_accounts(limit: int) -> builtins.list[str]:
            """The ids of accounts (at most `limit`) with a default LLM
            connection, oldest connection first: what a server-wide probe of
            the LLMs in use asks."""
            rows = Connection.objects.filter(is_default=True, kind__in=LLM_KIND_VALUES).order_by("id")
            return [str(account_id) for account_id in rows.values_list("account_id", flat=True)[:limit]]

        @staticmethod
        def secret_id_by_connection_id(connection_ids: Sequence[str]) -> dict[str, str]:
            """A map of each of these connections' ids to the id of the
            secret it points at now; a connection that's gone is missing from
            it. The vault's sweep asks a batch at a time (`vault.owners`)."""
            rows = Connection.objects.filter(id__in=connection_ids).values_list("id", "secret_id")
            return {str(connection_id): str(secret_id) for connection_id, secret_id in rows}

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("ConnectionService needs an account_id")
        self.account_id = account_id

    def _rows(self) -> models.QuerySet[Connection]:
        """The rows a step can point at (`ResourceRowsMixin`): the account's
        LLM connections."""
        return Connection.objects.filter(account_id=self.account_id, kind__in=LLM_KIND_VALUES)

    @cached_property
    def vault(self) -> SecretService:
        return SecretService(account_id=self.account_id)

    def list(self, *, after: str | None, limit: int, kind: ConnectionKind | None = None) -> builtins.list[Connection]:
        """Newest first, `limit` rows after the cursor id `after`."""
        rows = Connection.objects.filter(account_id=self.account_id)
        if kind is not None:
            rows = rows.filter(kind=kind.value)
        if after:
            rows = rows.filter(id__lt=after)
        return list(rows.order_by("-id")[:limit])

    def get(self, connection_id: str) -> Connection:
        """The account's connection `connection_id`; raises `Connection.DoesNotExist`."""
        return Connection.objects.get(id=connection_id, account_id=self.account_id)

    def find_by_kind(self, kind: ConnectionKind) -> Connection | None:
        """The account's connection of `kind`, one it keeps one of, or None."""
        if kind in LLM_KINDS:
            raise ValueError(f"an account keeps several {kind} connections: ask for one by id or the default")
        return Connection.objects.filter(account_id=self.account_id, kind=kind.value).first()

    def llms(self, limit: int) -> builtins.list[Connection]:
        """The account's LLM connections, the default first, then by name."""
        return list(self._rows().order_by("-is_default", "name", "id")[:limit])

    def default_llm(self) -> Connection | None:
        """The account's default LLM connection, or None when it has none."""
        return self._rows().filter(is_default=True).first()

    @staticmethod
    def redacted_settings(connection: Connection) -> dict[str, object]:
        """What every read shows: the clear settings and each secret that's
        set as `***` (one left empty is in the clear), the vault never opened."""
        secret_fields = settings_class(ConnectionKind(connection.kind)).SECRET_FIELDS
        masked = [name for name in secret_fields if name not in connection.settings]
        return {**connection.settings, **dict.fromkeys(masked, REDACTED)}

    def settings_of(self, connection: Connection) -> ConnectionSettingsBase:
        """The saved settings with their secrets, for the moment one is used
        (a check, a call to the service): the one place a row's secrets are
        opened, so it holds the row to this account first. Raises
        `SecretsUnreadable` when the key that sealed them is gone, and
        pydantic's `ValidationError` for a row today's checks refuse."""
        self._assert_scope(connection)
        cls = settings_class(ConnectionKind(connection.kind))
        return cls.model_validate({**connection.settings, **self._open_secrets(connection)})

    def usable(self, kind: ConnectionKind) -> UsableConnection:
        """The account's `kind` connection with its secrets, ready to call
        the service with; or `ConnectionNeeded` saying why not: there's
        none, its secrets can't be read (the key changed), the row fails
        today's checks, or this server's policy now refuses its address
        (scheme and an IP literal only: no DNS lookup, so a resolver's
        hiccup isn't read as a refusal; where a name resolves is checked at
        connect time)."""
        connection = self.find_by_kind(kind)
        if connection is None:
            raise ConnectionNeeded.missing(kind)
        return self.usable_of(connection)

    def usable_llm(self, connection_id: str | None) -> UsableConnection:
        """The LLM connection `connection_id`, or the account's default when
        None, with its secrets, as `usable` (`ConnectionNeeded` saying why
        not; `no_llm` when there's none to use)."""
        rows = self._rows()
        connection = rows.filter(is_default=True).first() if connection_id is None else self.find_by_id(connection_id)
        if connection is None:
            raise ConnectionNeeded.no_llm()
        return self.usable_of(connection)

    def usable_of(self, connection: Connection) -> UsableConnection:
        """`connection` (one this service read) with its secrets, as `usable`."""
        kind = ConnectionKind(connection.kind)
        cls = settings_class(kind)
        connection_id = str(connection.id)
        try:
            settings = self.settings_of(connection)
        except SecretsUnreadable as exc:
            raise ConnectionNeeded.key_unreadable(kind, connection_id) from exc
        except ValidationError as exc:
            raise ConnectionNeeded.row_stale(kind, connection_id) from exc
        if blocked := outbound_block_reason(str(getattr(settings, cls.ADDRESS_FIELD)), resolve_dns=False):
            raise ConnectionNeeded.address_blocked(kind, connection_id, blocked)
        return UsableConnection(connection_id, settings)

    def _open_secrets(self, connection: Connection) -> dict[str, str]:
        """The connection's secrets (one JSON object of the kind's secret
        fields, in the vault). Raises `SecretsUnreadable` when the key doesn't
        open them, they're gone, or they open to anything but an object."""
        try:
            opened = json.loads(
                self.vault.open(connection.secret_id, owner_kind=SECRET_OWNER_KIND, owner_id=str(connection.id))
            )
        except Secret.DoesNotExist as exc:
            raise SecretsUnreadable() from exc
        if not isinstance(opened, dict):
            raise SecretsUnreadable()
        return {str(name): str(value) for name, value in opened.items()}

    def _assert_scope(self, connection: Connection) -> None:
        if connection.account_id != self.account_id:
            raise ValueError(f"connection {connection.id} is not in account {self.account_id}")
