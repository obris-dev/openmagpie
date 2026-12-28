"""An account's connections: list, read, create, edit, delete. The one place
`Connection` rows are written (`ConnectionReads` reads them). A write is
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

import json
from functools import cached_property

from pydantic import ValidationError

from common.delivery_policy import delivery_url_refusal
from openmagpie_schema.connection_kinds import UnknownApiError, kind_label, settings_class
from openmagpie_schema.connections import (
    ConnectionCheckResponse,
    ConnectionInput,
    ConnectionKind,
    ConnectionSettingsBase,
)
from openmagpie_schema.masking import SecretNotKeptError
from openmagpie_schema.urls import url_origin
from vault.box import SecretsUnreadable
from vault.services import SecretOwner, SecretOwnerWrites

from ...models import Connection
from ...operations.check import ConnectionCheckOperation
from ...outbound import policy_of
from .._errors import RECONNECT_KEY, RECONNECT_ROW, ConnectionChanged, ConnectionGone, ConnectionRefused
from ._reads import SECRET_OWNER_KIND, ConnectionReads

_KIND = "kind"


class ConnectionService(ConnectionReads):
    """Connections of one account: its reads (`ConnectionReads`), and every write."""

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
        try:
            cls = settings_class(data.kind, data.settings)
        except UnknownApiError as exc:
            raise ConnectionRefused(str(exc), exc.field) from exc
        submitted = cls.model_validate(data.settings)
        saved, unusable = self._saved(prior)
        if unusable is not None and (masked := submitted.masked_secrets()):
            raise ConnectionRefused(unusable, masked[0])
        try:
            resolved = submitted.restored(saved)
        except SecretNotKeptError as exc:
            raise ConnectionRefused(str(exc), exc.field) from exc
        if refusal := delivery_url_refusal(str(getattr(resolved, cls.ADDRESS_FIELD)), policy=policy_of(cls.KIND)):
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

    def seed(self, *, user_id: str, settings: ConnectionSettingsBase) -> Connection:
        """A connection the server hands an account from its own settings
        (`LLMConnectionSeedOperation`), as `create` but not checked with the service:
        the operator's settings, taken as they are (a server that's down
        while this one starts mustn't lose them)."""
        connection = Connection(
            user_id=user_id, account_id=self.account_id, kind=settings.KIND.value, settings=settings.public()
        )
        self.writes.create(connection, self._secrets_json(settings))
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
        address = settings_class(ConnectionKind(connection.kind), connection.settings).ADDRESS_FIELD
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
        label = kind_label(kind)
        return ConnectionRefused(f"{label} is already connected: edit that connection instead", _KIND)

    @staticmethod
    def _refuse_unchecked(resolved: ConnectionSettingsBase) -> None:
        """Save only what the service accepts: its refusal under the field
        it's about."""
        result = ConnectionCheckOperation(resolved).run()
        if not result.ok:
            raise ConnectionRefused(result.error or "the check failed", result.field or resolved.ADDRESS_FIELD)
