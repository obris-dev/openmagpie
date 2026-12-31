"""An account's connections as read: by id or kind (of a kind it keeps
several of, its default), a row's settings masked for every read, and, the one place a row's secrets are opened
(through the vault), a connection ready to call its service with
(`usable`). `ConnectionService` adds the writes."""

from __future__ import annotations

import builtins
import json
from collections.abc import Sequence
from datetime import datetime
from functools import cached_property
from typing import NamedTuple

from django.db import models
from django.utils import timezone
from pydantic import ValidationError

from common.safe_http import outbound_block_reason
from openmagpie_schema.connection_kinds import UnknownApiError, keeps_a_default, keeps_several, settings_class
from openmagpie_schema.connections import ConnectionKind, ConnectionSettingsBase
from openmagpie_schema.masking import REDACTED
from vault.box import SecretsUnreadable
from vault.models import Secret
from vault.owners import SecretOwnerKind
from vault.services import SecretService

from ...models import Connection
from ...outbound import policy_of
from .._errors import ConnectionNeeded

# What holds a connection's secret, as the vault records it.
SECRET_OWNER_KIND = SecretOwnerKind.CONNECTION
# A connection's report columns: what its service last said, and when the
# background pass checks it again (`_report.py` writes them).
REPORTED_FIELD = "reported"
REPORT_DUE_FIELD = "report_due_at"


class UsableConnection(NamedTuple):
    """The account's connection of a kind, with its secrets opened: what a
    call to its service needs, and the row's version it was read at
    (`updated_at`, which every edit moves), so what's learned from the call
    is kept only while the row is still that one."""

    connection_id: str
    settings: ConnectionSettingsBase
    version: datetime


class ConnectionReads:
    """Connections of one account, read."""

    class Global:
        """Across accounts: what the vault's sweep, telemetry and the
        background check pass ask."""

        @staticmethod
        def llm_accounts(limit: int) -> builtins.list[str]:
            """The ids of accounts (at most `limit`) with an LLM connection,
            each once, oldest first: what a server-wide look at the LLMs in
            use asks."""
            rows = ConnectionReads.Global.one_per_account(ConnectionKind.LLM).order_by("id")
            return [str(account_id) for account_id in rows.values_list("account_id", flat=True)[:limit]]

        @staticmethod
        def account_count(kind: ConnectionKind) -> int:
            """How many accounts have a connection of `kind` (telemetry gauge)."""
            return ConnectionReads.Global.one_per_account(kind).count()

        @staticmethod
        def one_per_account(kind: ConnectionKind) -> models.QuerySet[Connection]:
            """One connection of `kind` per account that has any: its only
            one, or its default (the one-default key holds one per account).
            A kind kept several of without a default has no one row per
            account, so it's refused."""
            rows = Connection.objects.filter(kind=kind.value)
            if keeps_a_default(kind):
                return rows.filter(is_default=True)
            if keeps_several(kind):
                raise ValueError(f"{kind} connections have no one per account to count by")
            return rows

        @staticmethod
        def due_for_check(kind: ConnectionKind, *, limit: int) -> builtins.list[Connection]:
            """Connections of `kind` due a check now (`report_due_at`),
            soonest due first, at most `limit` (the background pass's work
            for one run)."""
            rows = Connection.objects.filter(kind=kind.value, **{f"{REPORT_DUE_FIELD}__lte": timezone.now()})
            return builtins.list(rows.order_by(REPORT_DUE_FIELD, "id")[:limit])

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

    def rows(self, kind: ConnectionKind) -> models.QuerySet[Connection]:
        """The account's connections of `kind`."""
        return Connection.objects.filter(account_id=self.account_id, kind=kind.value)

    def find_by_kind(self, kind: ConnectionKind) -> Connection | None:
        """The account's connection of `kind`, one it keeps one of, or None.
        Raises for a kind it keeps several of: ask for one by id or the default."""
        if keeps_several(kind):
            raise ValueError(f"an account keeps several {kind} connections: ask for one by id or the default")
        return self.rows(kind).first()

    def default_of(self, kind: ConnectionKind) -> Connection | None:
        """The account's default connection of `kind` (one that keeps a default), or None."""
        if not keeps_a_default(kind):
            raise ValueError(f"{kind} connections have no default: use find_by_kind")
        return self.rows(kind).filter(is_default=True).first()

    @staticmethod
    def redacted_settings(connection: Connection) -> dict[str, object]:
        """What every read shows: the clear settings and each secret that's
        set as `***` (one left empty is in the clear), the vault never opened."""
        try:
            secret_fields = settings_class(ConnectionKind(connection.kind), connection.settings).SECRET_FIELDS
        except UnknownApiError:  # an API a newer version saved: its secrets are in the vault, none here
            secret_fields = ()
        masked = [name for name in secret_fields if name not in connection.settings]
        return {**connection.settings, **dict.fromkeys(masked, REDACTED)}

    def settings_of(self, connection: Connection) -> ConnectionSettingsBase:
        """The saved settings with their secrets, for the moment one is used
        (a check, a call to the service): the one place a row's secrets are
        opened, so it holds the row to this account first. Raises
        `SecretsUnreadable` when the key that sealed them is gone, and
        pydantic's `ValidationError` for a row today's checks refuse."""
        self._assert_scope(connection)
        cls = settings_class(ConnectionKind(connection.kind), connection.settings)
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

    def has_llm(self) -> bool:
        """Whether the account has an LLM connection to run on (usable or
        not): its default, the one runs use."""
        return self.default_of(ConnectionKind.LLM) is not None

    def usable_named(self, kind: ConnectionKind, connection_id: str) -> UsableConnection:
        """The account's `kind` connection `connection_id` with its secrets, as
        `usable` (`ConnectionNeeded.missing` when it isn't one of the
        account's: never was, or deleted)."""
        connection = self.rows(kind).filter(id=connection_id).first()
        if connection is None:
            raise ConnectionNeeded.missing(kind)
        return self.usable_of(connection)

    def usable_llm(self, connection_id: str | None) -> UsableConnection:
        """The account's LLM connection `connection_id` (its default when
        None) with its secrets, as `usable` (`ConnectionNeeded.no_llm` when
        there's no such one: none at all, or the one named is gone)."""
        connection = (
            self.default_of(ConnectionKind.LLM)
            if connection_id is None
            else self.rows(ConnectionKind.LLM).filter(id=connection_id).first()
        )
        if connection is None:
            raise ConnectionNeeded.no_llm()
        return self.usable_of(connection)

    def usable_of(self, connection: Connection) -> UsableConnection:
        """`connection`, one of this account's, with its secrets, as `usable`
        (`settings_of` refuses another account's before opening its secrets)."""
        kind = ConnectionKind(connection.kind)
        connection_id = str(connection.id)
        try:
            cls = settings_class(kind, connection.settings)
        except UnknownApiError as exc:  # an API a newer version saved
            raise ConnectionNeeded.row_stale(kind, connection_id) from exc
        try:
            settings = self.settings_of(connection)
        except SecretsUnreadable as exc:
            raise ConnectionNeeded.key_unreadable(kind, connection_id, cls) from exc
        except ValidationError as exc:
            raise ConnectionNeeded.row_stale(kind, connection_id, cls) from exc
        address = str(getattr(settings, cls.ADDRESS_FIELD))
        if blocked := outbound_block_reason(address, resolve_dns=False, policy=policy_of(kind)):
            raise ConnectionNeeded.address_blocked(kind, connection_id, blocked, cls)
        return UsableConnection(connection_id, settings, connection.updated_at)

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
