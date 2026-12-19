"""Connect a watch to OpenBower: add the `bower` action that delivers to a
custom signal, either a new one created with columns for the watch's item
fields, or an existing one whose webhook URL is given (its columns read from
the URL and matched to the item fields by label).

Everything OpenBower-specific (creating a signal with the account's
connection, reading and matching an existing one, a field's column type)
is the integration's (`integrations.openbower`); this is the watch's side:
which item fields, the cadence and room checks, and adding the action. The
action keeps only the signal's webhook URL, which OpenBower can rotate on
its own.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from functools import cached_property

from pydantic import ValidationError

from integrations.openbower.columns import DerivedColumn, cell_columns
from integrations.openbower.exceptions import SignalAnsweredOddly, SignalCreatedOddly, SignalUnreachable
from integrations.openbower.services.signals import OpenBowerSignalService
from openmagpie_schema.watch import (
    BowerConnectColumn,
    BowerConnectInput,
    BowerConnectNew,
    build_watch_action_input,
)
from openmagpie_schema.watch_actions import BowerConfig, InputRef
from openmagpie_schema.watch_enums import WatchActionKind
from watches.models import Watch, WatchAction
from watches.policy import PolicyError, enforce_digest_interval

from ..item_fields import WatchItemFieldsService
from ..watches import WatchService
from ..watches._actions import ConcurrentChainError
from ._errors import ActionNotAdded, BowerConnectError, CreatedNotAdded, NoItemFields
from ._resolve import ChosenColumns, ResolvedSignal, choose, connect_columns, existing, planned

logger = logging.getLogger("watches")


@dataclass(frozen=True)
class BowerPlan:
    """What a connect would do: the signal (no id or keys yet when it would
    be created), its columns, the chosen item fields no column takes, and
    the ones the request left out."""

    external_id: str | None
    signal_label: str
    columns: list[BowerConnectColumn]
    unmatched_fields: list[str]
    left_out_fields: list[str]


@dataclass(frozen=True)
class BowerConnection:
    external_id: str
    signal_label: str
    columns: list[BowerConnectColumn]
    unmatched_fields: list[str]
    left_out_fields: list[str]
    action: WatchAction


# connect-bower's next step for a signal that may be, or is, in OpenBower
# (the shared create says what happened).
CONNECT_IF_THERE = "If it's there, connect it with its webhook URL, copied from OpenBower."
CONNECT_FROM_OPENBOWER = "Connect it with its webhook URL, copied from OpenBower."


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
    def signals(self) -> OpenBowerSignalService:
        return OpenBowerSignalService(account_id=self.account_id)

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
            signal = existing(request, chosen, self.signals)
        return BowerPlan(
            external_id=signal.external_id,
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
            signal = existing(request, chosen, self.signals)
        action = self._add(watch, request, signal)
        return BowerConnection(
            external_id=signal.external_id or "",
            signal_label=signal.label,
            columns=signal.columns,
            unmatched_fields=signal.unmatched_fields,
            left_out_fields=chosen.left_out,
            action=action,
        )

    def _created(self, request: BowerConnectNew, *, label: str, chosen: ChosenColumns) -> ResolvedSignal:
        """A new signal with a column per chosen field, its keys read back."""
        try:
            new = self.signals.create_for_fields(label=label, columns=chosen.columns)
        except SignalCreatedOddly as exc:
            made = ResolvedSignal.made(external_id=exc.external_id, label=exc.label)
            raise CreatedNotAdded(made.not_added(exc.reason)) from exc
        except SignalUnreachable as exc:
            # The shared create says what happened; connect-bower's next step.
            raise SignalUnreachable(f"{exc} {CONNECT_IF_THERE}") from exc
        except SignalAnsweredOddly as exc:
            raise SignalAnsweredOddly(f"{exc} {CONNECT_FROM_OPENBOWER}") from exc
        return replace(
            ResolvedSignal.made(external_id=new.external_id, label=new.label, url=new.webhook_url),
            columns=connect_columns(new.columns),
            column_map=new.column_map,
        )

    def _add(self, watch: Watch, request: BowerConnectInput, signal: ResolvedSignal) -> WatchAction:
        """The one step both routes share: the bower action, delivering to it."""
        try:
            return self._add_action(watch, request, url=signal.url, column_map=signal.column_map)
        except (PolicyError, ConcurrentChainError) as exc:
            logger.warning("bower connect: signal %s, action not added: %s", signal.external_id, exc)
            raise ActionNotAdded(signal.not_added(str(exc))) from exc
        except ValidationError as exc:
            # The messages only: the error's own text quotes the config, URL included.
            reasons = "; ".join(error["msg"] for error in exc.errors())
            logger.warning("bower connect: signal %s, action not added: %s", signal.external_id, reasons)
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
        usable (refused with the coded 409 `ConnectionNeeded`, as a connect
        would be), without calling OpenBower."""
        self.signals.usable()
