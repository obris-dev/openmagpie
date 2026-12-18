"""An account's connections: list, read, create, edit, delete. The one place
`Connection` rows are read or written, and the one place their secrets are
opened (`settings_of`, through the vault, `vault.SecretService`). A write is
checked as its kind says (`ConnectionSettingsBase`): its shape, a masked
secret kept only from the saved one at the same server (`restored`), the
address's write-time policy (`delivery_url_refusal`), and then the service
itself (`ConnectionCheckOperation`) whenever the key or the address is new.

The row and its secret are written as `vault.SecretOwnerWrites` writes any
owner's (the vault its own store; an edit writes only what changed, and is
refused when another edit wrote the row since it was read). A key moving to
another server is always a new secret, never the saved one kept, so a key
is only ever sent where it was entered for."""

from __future__ import annotations

import builtins
import json
from collections.abc import Sequence
from functools import cached_property
from typing import NamedTuple

from pydantic import ValidationError

from common.delivery_policy import delivery_url_refusal
from common.safe_http import outbound_block_reason
from openmagpie_schema.connections import (
    ConnectionCheckResponse,
    ConnectionInput,
    ConnectionKind,
    ConnectionSettingsBase,
    settings_class,
)
from openmagpie_schema.masking import REDACTED, SecretNotKeptError
from openmagpie_schema.urls import url_origin
from vault.box import SecretsUnreadable
from vault.models import Secret
from vault.owners import SecretOwnerKind
from vault.services import SecretOwner, SecretOwnerWrites, SecretService

from ..models import Connection
from ..operations.check import ConnectionCheckOperation
from ._errors import (
    RECONNECT_KEY,
    RECONNECT_ROW,
    ConnectionChanged,
    ConnectionGone,
    ConnectionNeeded,
    ConnectionRefused,
)

_KIND = "kind"
# What holds a connection's secret, as the vault records it.
SECRET_OWNER_KIND = SecretOwnerKind.CONNECTION


class UsableConnection(NamedTuple):
    """The account's connection of a kind, with its secrets opened: what a
    call to its service needs."""

    connection_id: str
    settings: ConnectionSettingsBase


class ConnectionService:
    """Connections of one account."""

    class Global:
        """Across accounts: what the vault's sweep asks."""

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

    @cached_property
    def writes(self) -> SecretOwnerWrites:
        owner = SecretOwner(
            objects=Connection.objects,
            kind=SECRET_OWNER_KIND,
            gone=ConnectionGone,
            changed=ConnectionChanged,
            taken=lambda connection: self._taken(ConnectionKind(connection.kind)),
        )
        return SecretOwnerWrites(owner, self.vault)

    # ── reads ──────────────────────────────────────────────────────────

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
        """The account's connection of `kind` (there's one at most), or None."""
        return Connection.objects.filter(account_id=self.account_id, kind=kind.value).first()

    @staticmethod
    def redacted_settings(connection: Connection) -> dict[str, object]:
        """What every read shows: the clear settings and each secret as
        `***`, the vault never opened."""
        secret_fields = settings_class(ConnectionKind(connection.kind)).SECRET_FIELDS
        return {**connection.settings, **dict.fromkeys(secret_fields, REDACTED)}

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
        cls = settings_class(kind)
        connection = self.find_by_kind(kind)
        if connection is None:
            raise ConnectionNeeded.missing(kind)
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

    # ── writes ─────────────────────────────────────────────────────────

    def resolve(self, data: ConnectionInput, prior: Connection | None) -> ConnectionSettingsBase:
        """`data`'s settings checked as its kind says, each secret sent back
        masked replaced by `prior`'s (None for a new one). Raises
        `ConnectionRefused` naming the field, or pydantic's `ValidationError`
        for the settings' shape (each under its setting's name)."""
        resolved, _saved = self._resolve(data, prior)
        return resolved

    def _resolve(
        self, data: ConnectionInput, prior: Connection | None
    ) -> tuple[ConnectionSettingsBase, ConnectionSettingsBase | None]:
        """`resolve`, and the saved settings it kept from (opened once, for
        an edit to compare against)."""
        if prior is not None:
            self._assert_scope(prior)
        if prior is not None and data.kind.value != prior.kind:
            raise ConnectionRefused(f"a connection's kind can't change: delete it and create a {data.kind} one", _KIND)
        cls = settings_class(data.kind)
        submitted = cls.model_validate(data.settings)
        saved, unusable = self._saved(prior)
        if unusable is not None and (masked := submitted.masked_secrets()):
            raise ConnectionRefused(unusable, masked[0])
        try:
            resolved = submitted.restored(saved)
        except SecretNotKeptError as exc:
            raise ConnectionRefused(str(exc), exc.field) from exc
        if refusal := delivery_url_refusal(str(getattr(resolved, cls.ADDRESS_FIELD))):
            raise ConnectionRefused(refusal, cls.ADDRESS_FIELD)
        return resolved, saved

    def check(self, data: ConnectionInput, prior: Connection | None) -> ConnectionCheckResponse:
        """What the service says of `data`'s settings, saving nothing."""
        return ConnectionCheckOperation(self.resolve(data, prior)).run()

    def build(self, *, user_id: str, data: ConnectionInput) -> Connection:
        """A new connection from `data`, checked with the service, unsaved
        (a dry run shows it as is; nothing goes in the vault)."""
        connection, _resolved = self._build(user_id=user_id, data=data)
        return connection

    def create(self, *, user_id: str, data: ConnectionInput) -> Connection:
        """Its secret first, then the row pointing at it. A second connection
        of the kind saved between the check and here (the unique constraint)
        is the same refusal, and its secret is dropped."""
        connection, resolved = self._build(user_id=user_id, data=data)
        self.writes.create(connection, self._secrets_json(resolved))
        return connection

    def update(self, connection: Connection, data: ConnectionInput, *, dry_run: bool) -> Connection:
        """Writes only what changed (`SecretOwnerWrites.update`): the key
        alone, in place; the settings alone; or both, as a new secret. A
        saved key that can't be read is written anew, and an address on
        another server always takes a new secret, even holding the same key.
        Raises `ConnectionChanged` when another edit wrote it since it was
        read, `ConnectionGone` when it was deleted."""
        stored = dict(connection.settings)
        connection, resolved, prior = self._build_update(connection, data)
        if dry_run:
            return connection
        address = settings_class(ConnectionKind(connection.kind)).ADDRESS_FIELD
        moved = url_origin(str(connection.settings.get(address, ""))) != url_origin(str(stored.get(address, "")))
        secrets_changed = prior is None or moved or resolved.secrets() != prior.secrets()
        self.writes.update(
            connection,
            value=self._secrets_json(resolved) if secrets_changed else None,
            fields={"settings": connection.settings} if connection.settings != stored else {},
        )
        return connection

    def delete(self, connection: Connection) -> None:
        """Disconnect: the row goes, then its secret, once the delete
        commits. Nothing points at a connection (a saved signal sends without
        it), so nothing refuses."""
        self._assert_scope(connection)
        self.writes.delete(connection)

    # ── helpers ────────────────────────────────────────────────────────

    def _build(self, *, user_id: str, data: ConnectionInput) -> tuple[Connection, ConnectionSettingsBase]:
        resolved = self.resolve(data, None)
        self._refuse_taken(data.kind)
        self._refuse_unchecked(resolved)
        connection = Connection(
            user_id=user_id, account_id=self.account_id, kind=data.kind.value, settings=resolved.public()
        )
        return connection, resolved

    def _build_update(
        self, connection: Connection, data: ConnectionInput
    ) -> tuple[Connection, ConnectionSettingsBase, ConnectionSettingsBase | None]:
        resolved, prior = self._resolve(data, connection)
        if resolved != prior:
            self._refuse_unchecked(resolved)
        connection.settings = resolved.public()
        return connection, resolved, prior

    @staticmethod
    def _secrets_json(resolved: ConnectionSettingsBase) -> str:
        """What the vault holds for a connection: its kind's secret fields."""
        return json.dumps(resolved.secrets(), sort_keys=True)

    def _saved(self, connection: Connection | None) -> tuple[ConnectionSettingsBase | None, str | None]:
        """The saved settings to keep, and when there are none to keep for a
        saved row, why (a message asking for them again): its secrets the
        key doesn't open, or a row saved before today's checks refuse it (a
        stricter address rule). Never raises for a stored row, so one can't
        fail its own edit (as `WebhookService.target_of`)."""
        if connection is None:
            return None, None
        try:
            return self.settings_of(connection), None
        except SecretsUnreadable:
            return None, RECONNECT_KEY
        except ValidationError:
            return None, RECONNECT_ROW

    def _refuse_taken(self, kind: ConnectionKind) -> None:
        """An account has one connection of each kind (a kind never changes,
        so only a create asks)."""
        if Connection.objects.filter(account_id=self.account_id, kind=kind.value).exists():
            raise self._taken(kind)

    @staticmethod
    def _taken(kind: ConnectionKind) -> ConnectionRefused:
        label = settings_class(kind).LABEL
        return ConnectionRefused(f"{label} is already connected: edit that connection instead", _KIND)

    @staticmethod
    def _refuse_unchecked(resolved: ConnectionSettingsBase) -> None:
        """Save only what the service accepts: its refusal under the field
        it's about."""
        result = ConnectionCheckOperation(resolved).run()
        if not result.ok:
            raise ConnectionRefused(result.error or "the check failed", result.field or resolved.ADDRESS_FIELD)

    def _assert_scope(self, connection: Connection) -> None:
        if connection.account_id != self.account_id:
            raise ValueError(f"connection {connection.id} is not in account {self.account_id}")
