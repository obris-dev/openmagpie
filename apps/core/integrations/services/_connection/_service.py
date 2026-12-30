"""An account's connections: list, read, create, edit, delete. The one place
`Connection` rows are written, with its `reports` (`_report.py`: what each
service reported; `ConnectionReads` reads them). A write is
checked as its kind says (`ConnectionSettingsBase`): its shape, a masked
secret kept only from the saved one at the same server (`restored`), the
address's write-time policy (`delivery_url_refusal`), and then the service
itself (`ConnectionCheckOperation`) whenever the key or the address is new.

The row and its secret are written as `vault.SecretOwnerWrites` writes any
owner's (the vault its own store; an edit writes only what changed, and is
refused when another edit wrote the row since it was read). A key moving to
another server is always a new secret, never the saved one kept, so a key
is only ever sent where it was entered for.

An account keeps one connection of most kinds and several of a kind that
keeps several (an LLM's, a Slack workspace's), named, an LLM one the default
(`ConnectionRules`). An edit of a Slack token is refused for another
workspace than its report's (`_service_id`).
A step runs on the LLM connection it names, else the default. An LLM
connection's delete goes through `watches`' `ResourceDeleteOperation`
(refused while a step uses it), which calls `delete` here."""

from __future__ import annotations

import builtins
import json
from collections.abc import Callable
from functools import cached_property

from django.db import models
from django.utils import timezone
from pydantic import ValidationError

from common.delivery_policy import delivery_url_refusal
from openmagpie_schema.connection_kinds import CONNECTION_KINDS, UnknownApiError, settings_class
from openmagpie_schema.connections import (
    FOR_CHECK,
    ConnectionCheckResponse,
    ConnectionInput,
    ConnectionKind,
    ConnectionSettingsBase,
    ConnectionSettingsInput,
)
from openmagpie_schema.masking import SecretNotKeptError
from openmagpie_schema.urls import url_origin
from vault.box import SecretsUnreadable
from vault.services import SecretOwner, SecretOwnerWrites

from ...models import Connection
from ...operations.check import ConnectionCheckOperation
from ...outbound import policy_of
from .._errors import (
    RECONNECT_KEY,
    RECONNECT_ROW,
    ConnectionChanged,
    ConnectionDefaultTaken,
    ConnectionGone,
    ConnectionRefused,
)
from ._reads import SECRET_OWNER_KIND, ConnectionReads
from ._report import ConnectionReports, SaveCheck, checked_fields, report_of
from ._rules import DEFAULT_FIELD, NAME_FIELD, ConnectionRules

_KIND = "kind"


class ConnectionService(ConnectionReads):
    """Connections of one account: its reads (`ConnectionReads`), and every write."""

    @cached_property
    def connection_rules(self) -> ConnectionRules:
        return ConnectionRules(self.rows)

    @cached_property
    def reports(self) -> ConnectionReports:
        """What its connections' services last reported (`_report.py`)."""
        return ConnectionReports(self.rows, self.usable_of)

    @cached_property
    def writes(self) -> SecretOwnerWrites:
        owner = SecretOwner(
            objects=Connection.objects,
            kind=SECRET_OWNER_KIND,
            gone=ConnectionGone,
            changed=ConnectionChanged,
            taken=lambda connection: self.connection_rules.taken_meanwhile(connection),
        )
        return SecretOwnerWrites(owner, self.vault)

    # ── writes ─────────────────────────────────────────────────────────

    def resolve(self, data: ConnectionSettingsInput, prior: Connection | None) -> ConnectionSettingsBase:
        """`data`'s settings checked as its kind says, each secret sent back
        masked replaced by `prior`'s (None for a new one). Raises
        `ConnectionRefused` naming the field, or pydantic's `ValidationError`
        for the settings' shape (each under its setting's name)."""
        resolved, _saved = self._resolve(data, prior)
        return resolved

    def _resolve(
        self, data: ConnectionSettingsInput, prior: Connection | None, *, for_check: bool = False
    ) -> tuple[ConnectionSettingsBase, ConnectionSettingsBase | None]:
        """`resolve`, and the saved settings it kept from (opened once, for
        an edit to compare against); `for_check`, read as a check reads them
        (`FOR_CHECK`)."""
        if prior is not None:
            self._assert_scope(prior)
        if prior is not None and data.kind.value != prior.kind:
            raise ConnectionRefused(f"a connection's kind can't change: delete it and create a {data.kind} one", _KIND)
        submitted = read_settings(data.kind, data.settings, for_check=for_check)
        saved, unusable = self._saved(prior)
        if unusable is not None and (masked := submitted.masked_secrets()):
            raise ConnectionRefused(unusable, masked[0])
        try:
            resolved = submitted.restored(saved)
        except SecretNotKeptError as exc:
            raise ConnectionRefused(str(exc), exc.field) from exc
        return resolved, saved

    def check(self, data: ConnectionSettingsInput, prior: Connection | None) -> ConnectionCheckResponse:
        """What the service says of `data`'s settings, saving nothing (read
        as its kind's check reads them: an LLM's with no default model yet),
        with where it answers when that isn't the address given."""
        resolved, _saved = self._resolve(data, prior, for_check=True)
        return ConnectionCheckOperation(resolved, nearby=True, service_id=_service_id(prior)).run()

    def build(self, *, user_id: str, data: ConnectionInput) -> Connection:
        """A new connection from `data`, checked with the service, unsaved
        (a dry run shows it as is; nothing goes in the vault)."""
        connection, _resolved, _checked = self._build(user_id=user_id, data=data)
        return connection

    def create(self, *, user_id: str, data: ConnectionInput) -> Connection:
        """Its secret first, then the row pointing at it. A second connection
        of the kind (or of the name) saved between the check and here (the
        unique constraint) is the same refusal, and its secret is dropped.
        What the check said is kept as its report, in the insert."""
        connection, resolved, checked = self._build(user_id=user_id, data=data)
        for field, value in checked_fields(ConnectionKind(connection.kind), checked).items():
            setattr(connection, field, value)
        self._insert(connection, resolved, asked=bool(data.is_default))
        return connection

    def seed(self, *, user_id: str, settings: ConnectionSettingsBase) -> Connection:
        """A connection the server hands an account from its own settings
        (`LLMConnectionSeedOperation`), as `create` but not checked with the
        service, named for its host: the operator's settings, taken as they
        are (a server that's down while this one starts mustn't lose them)."""
        name = self.connection_rules.seed_name(settings.KIND, str(getattr(settings, settings.ADDRESS_FIELD)))
        connection = self._new_row(user_id=user_id, kind=settings.KIND, name=name, resolved=settings, is_default=None)
        self._insert(connection, settings, asked=False)
        return connection

    def _insert(self, connection: Connection, resolved: ConnectionSettingsBase, *, asked: bool) -> None:
        """The row, with the account's other default cleared in its
        transaction when this one was asked to be the default. One that's
        the default only as the account's first (`asked` false) clears
        nothing: when another was saved as the default meanwhile (the
        one-default index), it's saved as not the default instead."""
        kind = ConnectionKind(connection.kind)
        before = self._clearing_default(kind, except_id=None) if asked else None
        try:
            self.writes.create(connection, self._secrets_json(resolved), before=before)
        except ConnectionDefaultTaken:
            if asked:
                raise
            connection.is_default = False
            self.writes.create(connection, self._secrets_json(resolved))

    def update(self, connection: Connection, data: ConnectionInput, *, dry_run: bool) -> Connection:
        """Writes only what changed (`SecretOwnerWrites.update`): the key
        alone, in place; the settings alone; or both, as a new secret. A
        saved key that can't be read is written anew, and an address on
        another server always takes a new secret, even holding the same key.
        Made the default, the account's other default is cleared in the same
        row write. Raises `ConnectionChanged` when another edit wrote it
        since it was read, `ConnectionGone` when it was deleted,
        `ConnectionDefaultTaken` when another was made the default meanwhile.
        New settings were checked: what the check said is kept as its
        report right after the edit, only if no other write came between
        (`ConnectionReports.record_check`)."""
        stored, stored_name, was_default = dict(connection.settings), connection.name, connection.is_default
        connection, resolved, prior, checked = self._build_update(connection, data)
        if dry_run:
            return connection
        address = settings_class(ConnectionKind(connection.kind), connection.settings).ADDRESS_FIELD
        moved = url_origin(str(connection.settings.get(address, ""))) != url_origin(str(stored.get(address, "")))
        secrets_changed = prior is None or moved or resolved.secrets() != prior.secrets()
        fields: dict[str, object] = {"settings": connection.settings} if connection.settings != stored else {}
        if connection.name != stored_name:
            fields[NAME_FIELD] = connection.name
        if connection.is_default != was_default:
            fields[DEFAULT_FIELD] = connection.is_default
        kind = ConnectionKind(connection.kind)
        made_default = connection.is_default and not was_default
        self.writes.update(
            connection,
            value=self._secrets_json(resolved) if secrets_changed else None,
            fields=fields,
            before=self._clearing_default(kind, except_id=str(connection.id)) if made_default else None,
        )
        if checked is not None:
            self.reports.record_check(connection, checked)
        return connection

    def delete(self, connection: Connection) -> None:
        """Disconnect: the row goes, then its secret, once the delete
        commits. The default is refused while the account has others of its
        kind (`ConnectionDeleteRefused`); the last can go. Only the
        row as it was read goes (`ConnectionChanged` when another write came
        since, as one that made it the default)."""
        self._assert_scope(connection)
        self.connection_rules.refuse_delete(connection)
        self.writes.delete(connection, if_unchanged=True)

    # ── helpers ────────────────────────────────────────────────────────

    def _build(self, *, user_id: str, data: ConnectionInput) -> tuple[Connection, ConnectionSettingsBase, SaveCheck]:
        resolved = self.resolve(data, None)
        address = str(getattr(resolved, resolved.ADDRESS_FIELD))
        # A name given is refused before the service is called; one left out
        # can be what the check says the service calls it.
        if data.name is not None:
            name = self.connection_rules.name_for(data.kind, data.name, prior=None, address=address)
        self.connection_rules.refuse_create(data.kind, data.is_default)
        checked = self._refuse_unchecked(resolved)
        if data.name is None:
            service_name = checked.result.workspace
            name = self.connection_rules.name_for(
                data.kind, None, prior=None, address=address, service_name=service_name
            )
        connection = self._new_row(
            user_id=user_id, kind=data.kind, name=name, resolved=resolved, is_default=data.is_default
        )
        return connection, resolved, checked

    def _new_row(
        self,
        *,
        user_id: str,
        kind: ConnectionKind,
        name: str,
        resolved: ConnectionSettingsBase,
        is_default: bool | None,
    ) -> Connection:
        """The unsaved row, its default as `ConnectionRules` says."""
        return Connection(
            user_id=user_id,
            account_id=self.account_id,
            kind=kind.value,
            name=name,
            is_default=self.connection_rules.default_for(kind, is_default),
            settings=resolved.public(),
        )

    def _build_update(
        self, connection: Connection, data: ConnectionInput
    ) -> tuple[Connection, ConnectionSettingsBase, ConnectionSettingsBase | None, SaveCheck | None]:
        resolved, prior = self._resolve(data, connection)
        address = str(getattr(resolved, resolved.ADDRESS_FIELD))
        name = self.connection_rules.name_for(
            ConnectionKind(connection.kind), data.name, prior=connection, address=address
        )
        self.connection_rules.refuse_edit(connection, data.is_default)
        checked = self._refuse_unchecked(resolved, service_id=_service_id(connection)) if resolved != prior else None
        connection.settings = resolved.public()
        connection.name = name
        if data.is_default:
            connection.is_default = True
        return connection, resolved, prior, checked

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
            return None, RECONNECT_KEY.format(secret=self._secret_words(connection))
        except ValidationError:
            return None, RECONNECT_ROW.format(secret=self._secret_words(connection))

    @staticmethod
    def _secret_words(connection: Connection) -> str:
        return CONNECTION_KINDS[ConnectionKind(connection.kind)].secret_words()

    def _clearing_default(self, kind: ConnectionKind, *, except_id: str | None) -> Callable[[], None]:
        """The row write that clears the account's default of `kind` (but
        `except_id`), for a write that makes another the default to run in
        its own row transaction. A row it clears reads as changed to an edit
        that read it before (`updated_at`). It first locks every row the
        write changes (the old default and the new) in id order, as a step
        save locks the connections it names (`ResourceRowsMixin.lock_existing`),
        so the two take them in one order and can't deadlock."""

        def clear() -> None:
            changed = self.rows(kind).filter(models.Q(is_default=True) | models.Q(id=except_id))
            builtins.list(changed.select_for_update(no_key=True).order_by("id").values_list("id", flat=True))
            rows = self.rows(kind).filter(is_default=True)
            if except_id is not None:
                rows = rows.exclude(id=except_id)
            rows.update(is_default=False, updated_at=timezone.now())

        return clear

    @staticmethod
    def _refuse_unchecked(resolved: ConnectionSettingsBase, *, service_id: str | None = None) -> SaveCheck:
        """Save only what the service accepts (for an edit, of the account
        at its service it already is: `service_id`): its refusal under the
        field it's about; what it said and when, when it accepts."""
        at = timezone.now()
        result = ConnectionCheckOperation(resolved, service_id=service_id).run()
        if not result.ok:
            raise ConnectionRefused(result.error or "the check failed", result.field or resolved.ADDRESS_FIELD)
        return SaveCheck(result, at)


def _service_id(connection: Connection | None) -> str | None:
    """Which of its service's accounts a saved connection is, as its report
    says (a Slack workspace's id); None for a new one, or with no report."""
    report = report_of(connection) if connection is not None else None
    return report.service_id() if report is not None else None


def read_settings(kind: ConnectionKind, settings: dict, *, for_check: bool = False) -> ConnectionSettingsBase:
    """`settings` read as `kind` (and the API they name) says, before any
    account's are restored into them; `for_check`, as a check reads them
    (`FOR_CHECK`). Raises pydantic's `ValidationError` for their shape, or
    `ConnectionRefused` naming the field: an API it doesn't speak, an address
    the outbound rule refuses."""
    try:
        cls = settings_class(kind, settings)
    except UnknownApiError as exc:
        raise ConnectionRefused(str(exc), exc.field) from exc
    read = cls.model_validate(settings, context=FOR_CHECK if for_check else None)
    if refusal := delivery_url_refusal(str(getattr(read, cls.ADDRESS_FIELD)), policy=policy_of(cls.KIND)):
        raise ConnectionRefused(refusal, cls.ADDRESS_FIELD)
    return read
