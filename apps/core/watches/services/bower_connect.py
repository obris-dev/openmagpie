"""Connect a watch to OpenBower: add the `bower` action that delivers to a
custom signal, either a new one created with columns for the watch's item
fields, or an existing one whose webhook URL is given (its columns read from
the URL and matched to the item fields by label).

A new signal is created with the account's OpenBower connection (its server
and API key, saved once and sealed: `connections`); the key is never logged
or answered with, and the action keeps only the signal's webhook URL, which
OpenBower can rotate on its own.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from functools import cached_property

import httpx
from pydantic import BaseModel, ValidationError

from connections.services import ConnectionService
from openmagpie_schema.connections import ConnectionKind, ConnectionProblem, OpenBowerSettings
from openmagpie_schema.watch import (
    BowerConnectColumn,
    BowerConnectInput,
    BowerConnectNew,
    build_watch_action_input,
)
from openmagpie_schema.watch_actions import BowerConfig, InputRef
from openmagpie_schema.watch_enums import WatchActionKind
from vault.box import SecretsUnreadable
from watches.models import Watch, WatchAction
from watches.policy import PolicyError, enforce_digest_interval

from . import _bower_http
from ._bower_errors import (
    ActionNotAdded,
    AddressBlocked,
    BowerAnsweredOddly,
    BowerConnectError,
    BowerRefused,
    BowerUnreachable,
    NoItemFields,
    NotConnected,
    is_outage,
)
from ._bower_fields import ChosenColumns, DerivedColumn, cell_columns, choose
from ._bower_resolve import ResolvedSignal, existing, planned
from .item_fields import WatchItemFieldsService
from .watches import WatchService
from .watches._actions import ConcurrentChainError

logger = logging.getLogger("watches")

SIGNALS_PATH = "/v1/signals"
# How a refused or blocked OpenBower address is named in a message.
_ADDRESS = "the OpenBower address"
# The most of OpenBower's refusal a connect relays to its caller.
RELAYED_DETAIL_MAX_LENGTH = 300
CUSTOM_SIGNAL_TYPE = "custom"


class _CreatedColumn(BaseModel):
    key: str
    label: str
    type: str


class _CreatedSheet(BaseModel):
    id: str
    label: str
    columns: list[_CreatedColumn]


class _CreatedSignal(BaseModel):
    """The part of OpenBower's create answer a connect reads."""

    sheet: _CreatedSheet
    webhook_url: str


@dataclass(frozen=True)
class BowerPlan:
    """What a connect would do: the signal (no id or keys yet when it would
    be created), its columns, the chosen item fields no column takes, and
    the ones the request left out."""

    signal_id: str | None
    signal_label: str
    columns: list[BowerConnectColumn]
    unmatched_fields: list[str]
    left_out_fields: list[str]


@dataclass(frozen=True)
class BowerConnection:
    signal_id: str
    signal_label: str
    columns: list[BowerConnectColumn]
    unmatched_fields: list[str]
    left_out_fields: list[str]
    action: WatchAction


class BowerConnectService:
    def __init__(self, *, account_id: str) -> None:
        self.account_id = account_id

    @cached_property
    def watches(self) -> WatchService:
        return WatchService(account_id=self.account_id)

    @cached_property
    def item_fields_svc(self) -> WatchItemFieldsService:
        return WatchItemFieldsService(account_id=self.account_id)

    @cached_property
    def connections(self) -> ConnectionService:
        return ConnectionService(account_id=self.account_id)

    def columns_for(self, watch: Watch) -> list[DerivedColumn]:
        """One column per field the watch's items have that a cell can hold
        (the item fields, in their order, less lists and objects)."""
        fields = self.item_fields_svc.fields(watch)
        if not fields:
            raise NoItemFields("the watch's feeds have no sources, so there are no item fields to send")
        return cell_columns(fields)

    def chosen_for(self, watch: Watch, request: BowerConnectInput) -> ChosenColumns:
        """The columns the request sends: the fields it names, or every one.
        Also where a preview and a connect refuse the cadence, a full chain
        and (for a new signal) an unusable OpenBower connection, before any
        call to OpenBower, so neither leaves a created signal."""
        try:
            enforce_digest_interval(request)
            self.watches.action_svc.assert_room(str(watch.initial_path_id))
        except PolicyError as exc:
            raise BowerConnectError(str(exc)) from exc
        chosen = choose(self.columns_for(watch), request.fields)
        # After the request's own checks, so one that can't be taken says so
        # before asking for a connection.
        if isinstance(request, BowerConnectNew):
            self.assert_connected()
        return chosen

    def preview(self, watch: Watch, request: BowerConnectInput) -> BowerPlan:
        """What a connect would do, adding nothing. A create calls OpenBower
        not at all; an existing signal's columns are read from its URL."""
        chosen = self.chosen_for(watch, request)
        if isinstance(request, BowerConnectNew):
            signal = planned(request.label or watch.name, chosen)
        else:
            signal = existing(request, chosen)
        return BowerPlan(
            signal_id=signal.signal_id,
            signal_label=signal.label,
            columns=signal.columns,
            unmatched_fields=signal.unmatched_fields,
            left_out_fields=chosen.left_out,
        )

    def connect(self, watch: Watch, request: BowerConnectInput) -> BowerConnection:
        chosen = self.chosen_for(watch, request)
        if isinstance(request, BowerConnectNew):
            signal = self._created(request, label=request.label or watch.name, chosen=chosen)
        else:
            signal = existing(request, chosen)
        action = self._add(watch, request, signal)
        return BowerConnection(
            signal_id=signal.signal_id or "",
            signal_label=signal.label,
            columns=signal.columns,
            unmatched_fields=signal.unmatched_fields,
            left_out_fields=chosen.left_out,
            action=action,
        )

    def _created(self, request: BowerConnectNew, *, label: str, chosen: ChosenColumns) -> ResolvedSignal:
        """A new signal with a column per chosen field, its keys read back."""
        created = self._create_signal(label=label, columns=chosen.columns)
        signal = ResolvedSignal(
            signal_id=created.sheet.id,
            label=created.sheet.label,
            url=created.webhook_url,
            columns=[],
            column_map={},
            unmatched_fields=[],
            created=True,
        )
        try:
            columns, column_map = _created_columns(created, chosen.columns)
        except BowerAnsweredOddly as exc:
            raise BowerAnsweredOddly(signal.not_added(str(exc))) from exc
        return replace(signal, columns=columns, column_map=column_map)

    def _add(self, watch: Watch, request: BowerConnectInput, signal: ResolvedSignal) -> WatchAction:
        """The one step both routes share: the bower action, delivering to it."""
        try:
            return self._add_action(watch, request, url=signal.url, column_map=signal.column_map)
        except (PolicyError, ConcurrentChainError) as exc:
            logger.warning("bower connect: signal %s, action not added: %s", signal.signal_id, exc)
            raise ActionNotAdded(signal.not_added(str(exc))) from exc
        except ValidationError as exc:
            # The messages only: the error's own text quotes the config, URL included.
            reasons = "; ".join(error["msg"] for error in exc.errors())
            logger.warning("bower connect: signal %s, action not added: %s", signal.signal_id, reasons)
            raise ActionNotAdded(signal.not_added(reasons)) from exc

    def _add_action(
        self, watch: Watch, request: BowerConnectInput, *, url: str, column_map: dict[str, str]
    ) -> WatchAction:
        columns: dict[str, InputRef] = dict(column_map)  # item fields only
        config = BowerConfig(
            url=url,
            columns=columns,
            delivery=request.delivery,
            digest_interval_seconds=request.digest_interval_seconds,
        )
        dumped = config.model_dump(mode="json")
        spec = build_watch_action_input(kind=WatchActionKind.BOWER.value, config=dumped)
        return self.watches.action_svc.add(path_id=watch.initial_path_id, action=spec, rank=request.rank)

    def assert_connected(self) -> None:
        """Preflight for a new signal: the account's OpenBower connection is
        usable, refused (409 `NotConnected`) as a connect would be, without
        calling OpenBower. Opening it is the check: a key this server can't
        read, or a row today's checks refuse, is only known by opening it; and
        an address the outbound policy now blocks is refused here too. A key
        OpenBower has revoked is only known by calling it (the connect's
        create says so)."""
        self.openbower()

    def openbower(self) -> tuple[str, OpenBowerSettings]:
        """The account's OpenBower connection: its id, and its settings with
        the key opened from the vault for the create. Opened once per
        request (a preview's check and the create share it). Refused (409)
        when there's none, its key can't be read, or this server can't call
        its address now."""
        return self._usable_openbower

    @cached_property
    def _usable_openbower(self) -> tuple[str, OpenBowerSettings]:
        connections = self.connections
        connection = connections.find_by_kind(ConnectionKind.OPENBOWER)
        if connection is None:
            raise NotConnected("OpenBower isn't connected to this account.", problem=ConnectionProblem.MISSING)
        try:
            settings = connections.settings_of(connection)
        except SecretsUnreadable as exc:
            raise NotConnected(
                "OpenBower's saved API key can't be read anymore: this server's encryption key changed.",
                problem=ConnectionProblem.RECONNECT,
                connection_id=connection.id,
                fields=OpenBowerSettings.SECRET_FIELDS,
            ) from exc
        except ValidationError as exc:
            raise NotConnected(
                "OpenBower's saved connection doesn't pass today's checks: enter its address and API key again.",
                problem=ConnectionProblem.RECONNECT,
                connection_id=connection.id,
            ) from exc
        if not isinstance(settings, OpenBowerSettings):
            raise TypeError(f"connection {connection.id} is {connection.kind}, not an OpenBower one")
        if blocked := _bower_http.address_block_reason(settings.server_url + SIGNALS_PATH):
            # Saved under an older policy (a local http:// OpenBower, before
            # private addresses were blocked): its address needs changing.
            raise NotConnected(
                f"This server can't call OpenBower's saved address now: {blocked}.",
                problem=ConnectionProblem.RECONNECT,
                connection_id=connection.id,
            )
        return connection.id, settings

    def _create_signal(self, *, label: str, columns: list[DerivedColumn]) -> _CreatedSignal:
        connection_id, openbower = self.openbower()  # its address checked there
        url = openbower.server_url + SIGNALS_PATH
        body = {
            "type": CUSTOM_SIGNAL_TYPE,
            "label": label,
            "columns": [{"label": column.label, "type": column.type} for column in columns],
        }
        headers = {"Authorization": f"Bearer {openbower.api_key}"}
        try:
            response = _bower_http.post(url, field=_ADDRESS, json=body, headers=headers)
        except AddressBlocked as exc:
            # The saved address resolves somewhere blocked now: the same
            # refusal as the preflight's, for the address saved.
            raise NotConnected(
                f"This server can't call OpenBower's saved address now: {exc}.",
                problem=ConnectionProblem.RECONNECT,
                connection_id=connection_id,
            ) from exc
        except httpx.HTTPError as exc:
            logger.warning("bower connect: create failed %s", type(exc).__name__)
            raise BowerUnreachable(
                f"OpenBower did not answer at {openbower.server_url} ({type(exc).__name__})"
            ) from exc
        status = response.status_code
        if is_outage(status):
            raise BowerUnreachable(f"OpenBower could not create the signal now ({status}); try again later")
        if status in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
            # The saved key, not this request: revoked, expired, or not allowed
            # to create signals.
            raise NotConnected(
                "OpenBower didn't accept the saved API key: it may have been revoked, or not be allowed to create signals.",
                problem=ConnectionProblem.RECONNECT,
                connection_id=connection_id,
                fields=OpenBowerSettings.SECRET_FIELDS,
            )
        if status != httpx.codes.CREATED:
            raise BowerRefused(f"OpenBower refused the signal ({status}): {_detail(response)}")
        try:
            return _CreatedSignal.model_validate(response.json())
        except (ValueError, ValidationError) as exc:
            raise BowerAnsweredOddly("OpenBower's answer to the create was not a signal") from exc


def _created_columns(
    created: _CreatedSignal, derived: list[DerivedColumn]
) -> tuple[list[BowerConnectColumn], dict[str, str]]:
    """The created signal's columns, keyed back to the item fields they were
    made for (by label), and the action's column key -> field map."""
    by_label = {column.label: column for column in created.sheet.columns}
    column_map: dict[str, str] = {}
    answered: list[BowerConnectColumn] = []
    for column in derived:
        made = by_label.get(column.label)
        if made is None:
            raise BowerAnsweredOddly(f"OpenBower created the signal without a {column.label!r} column")
        column_map[made.key] = column.field
        answered.append(BowerConnectColumn(key=made.key, label=made.label, type=made.type, field=column.field))
    return answered, column_map


def _detail(response: httpx.Response) -> str:
    """OpenBower's own words for a refusal: its `detail` or `error` string,
    cut to a bound. Nothing else of the body is relayed, so the answer never
    echoes whatever an address that is not OpenBower sent back."""
    try:
        body = response.json()
    except ValueError:
        return response.reason_phrase
    detail = body.get("detail") or body.get("error") if isinstance(body, dict) else None
    if isinstance(detail, str) and detail:
        return detail[:RELAYED_DETAIL_MAX_LENGTH]
    return response.reason_phrase
