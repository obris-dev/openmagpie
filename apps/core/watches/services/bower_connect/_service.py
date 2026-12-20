"""Send a watch's step to an OpenBower signal, saved in Settings | OpenBower:
a new signal made with the step's columns (named, each with what fills it;
item fields picked; or, naming none, the outputs of the steps before it,
then the item's title and url), or an existing one whose webhook URL is given
(its columns read from the URL and matched to the item fields by label). The
step is a new `bower` step, or one of the watch's own (`step_id`) pointed at
the signal.

Every check of ours first (`_preflight`): the step being the watch's, and the
step's settings as its save will write them, checked by the step service's
own checks (its timing, room in the chain, its inputs given by the chain),
then the signal's own (its name, its columns, the connection), all before
OpenBower is called. Then the signal is made (or read) and saved, then the
step. A step that can't be
saved after that is `StepNotSaved`, carrying the saved signal, so nothing is
made twice.

Everything OpenBower-specific (making and saving a signal, reading and
matching an existing one, a field's column type) is the integration's
(`integrations.openbower`); this is the watch's side.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import cached_property

import ulid
from pydantic import ValidationError

from integrations.models import OpenBowerSignal
from integrations.openbower.columns import DerivedColumn
from integrations.openbower.exceptions import SignalError
from integrations.openbower.services.signals import WEBHOOK_URL_FIELD, NextStep, OpenBowerSignalService
from openmagpie_schema.openbower import OpenBowerSignalColumnSpec, OpenBowerSignalCreate, OpenBowerSignalImport
from openmagpie_schema.watch import (
    BowerConnectExisting,
    BowerConnectInput,
    BowerConnectNew,
    StepInputsResponse,
    build_watch_action_input,
)
from openmagpie_schema.watch_actions import BowerConfig, StepOutput
from openmagpie_schema.watch_enums import WatchActionKind
from watches.models import Watch, WatchAction
from watches.policy import PolicyError
from watches.registry import merge_config

from ..step_inputs import StepInputsService
from ..watches import WatchService
from ..watches._actions import ConcurrentChainError
from ..watches._chain_errors import ChainFullError
from ..watches._step_checks import check_new_step, check_step_edit
from ._errors import (
    NoSuchBowerStep,
    StepNotSaved,
    messages_of,
    signal_data_refused,
    step_refused,
    step_settings_refused,
)
from ._resolve import (
    ChosenColumns,
    ResolvedSignal,
    columns_for,
    connect_column,
    existing,
    planned,
    pointed_config,
    saved_config,
)

logger = logging.getLogger("watches")

_BOWER = WatchActionKind.BOWER.value
# The connect's own next step for a signal OpenBower may have made: connected
# by its webhook URL, it's saved and the step pointed at it in one go.
_CONNECT_NEXT = NextStep(
    if_there="If it's there, connect it with its webhook URL, copied from OpenBower.",
    from_openbower="Connect it with its webhook URL, copied from OpenBower.",
)


@dataclass(frozen=True)
class BowerPlan:
    """What a connect would do: the signal as it would be saved (no ids or
    keys yet when it would be made), and the chosen item fields it leaves
    out."""

    signal: ResolvedSignal
    left_out_fields: list[str]


@dataclass(frozen=True)
class BowerConnection:
    """A connect done: the signal saved, and the step as saved."""

    signal: ResolvedSignal
    left_out_fields: list[str]
    action: WatchAction


@dataclass(frozen=True)
class _Preflight:
    """Phase 1's answer: the connect's columns, the step it points (None: a
    new one), and that step's saved settings, which an edit starts from."""

    chosen: ChosenColumns
    step: WatchAction | None
    current: BowerConfig | None
    # The name the signal is saved as, and the saved signal an existing one already is.
    name: str
    saved: OpenBowerSignal | None


class BowerConnectService:
    def __init__(self, *, account_id: str) -> None:
        self.account_id = account_id

    @cached_property
    def watches(self) -> WatchService:
        return WatchService(account_id=self.account_id)

    @cached_property
    def step_inputs_svc(self) -> StepInputsService:
        return StepInputsService(account_id=self.account_id)

    @cached_property
    def signals(self) -> OpenBowerSignalService:
        return OpenBowerSignalService(account_id=self.account_id)

    def preview(self, watch: Watch, spec: BowerConnectInput, *, user_id: str) -> BowerPlan:
        """What a connect would do, saving nothing, refused as the connect
        would be (the same preflight). A new signal calls OpenBower not at
        all; an existing one's columns are read from its URL."""
        preflight = self._preflight(watch, spec, user_id=user_id)
        if isinstance(spec, BowerConnectNew):
            signal = planned(preflight.name, preflight.chosen)
        else:
            signal, _read = existing(spec, preflight.chosen, self.signals, label=preflight.name)
            if preflight.saved is not None:
                signal = _as_saved(signal, preflight.saved)
        return BowerPlan(signal=signal, left_out_fields=preflight.chosen.left_out)

    def connect(self, watch: Watch, spec: BowerConnectInput, *, user_id: str) -> BowerConnection:
        preflight = self._preflight(watch, spec, user_id=user_id)
        if isinstance(spec, BowerConnectNew):
            signal = self._made(preflight.name, preflight.chosen, user_id=user_id)
        else:
            signal, read = existing(spec, preflight.chosen, self.signals, label=preflight.name)
            saved = preflight.saved
            if saved is None:
                data = OpenBowerSignalImport(name=preflight.name, webhook_url=spec.webhook_url)
                saved = self.signals.import_signal(user_id=user_id, data=data, dry_run=False, read=read)
            signal = _as_saved(signal, saved)
        action = self._save_step(watch, spec, signal, preflight)
        return BowerConnection(signal=signal, left_out_fields=preflight.chosen.left_out, action=action)

    # ── every check of ours, before OpenBower is called ──────────

    def _preflight(self, watch: Watch, spec: BowerConnectInput, *, user_id: str) -> _Preflight:
        """Phase 1, before OpenBower is called: the connect's columns, step
        and signal name, worked out against the watch as it is now. Refused
        here for a step that isn't the watch's, a field the watch's items
        don't have, what the step's save would refuse (`_check_step`), and
        what the signal's own checks refuse (`_signal_checks`)."""
        step = self._step(watch, spec.step_id)
        current = saved_config(step) if step is not None else None
        # What the step can send, as the fields list says it: the item's fields a
        # cell can hold, and the outputs of the steps that run before it.
        options = self.step_inputs_svc.options_for(
            watch, _BOWER, step_id=str(step.id) if step is not None else None, rank=spec.rank
        )
        chosen = columns_for(spec, _item_columns(options), earlier_outputs=_earlier_outputs(options))
        self._check_step(watch, spec, chosen, step=step, current=current)
        # After the connect's own checks, so one that can't be taken says so
        # before the signal's.
        name, saved = self._signal_checks(watch, spec, chosen, user_id=user_id)
        return _Preflight(chosen=chosen, step=step, current=current, name=name, saved=saved)

    def _signal_checks(
        self, watch: Watch, spec: BowerConnectInput, chosen: ChosenColumns, *, user_id: str
    ) -> tuple[str, OpenBowerSignal | None]:
        """The signal's own checks, as its service makes them before anything
        is made (its dry runs, OpenBower not asked): the name it's saved as
        (the one given, else the watch's, numbered when taken) and, for an
        existing signal already saved, that saved one. A new signal: its name
        and columns as a create takes them, the name free, the connection
        usable. An existing one already saved: its saved URL is this one (a
        rotated URL is given to the saved signal first); one not saved yet:
        checked as an import (the URL, the name free)."""
        if isinstance(spec, BowerConnectExisting) and (saved := self.signals.saved_for(spec.webhook_url)):
            if self.signals.webhook_url_of(saved) != spec.webhook_url:
                raise SignalError(
                    f"This signal is saved as {saved.name} with another webhook URL. Give {saved.name} this one first.",
                    field=WEBHOOK_URL_FIELD,
                )
            return saved.name, saved
        name = spec.name or self.signals.free_name(watch.name)
        try:
            if isinstance(spec, BowerConnectNew):
                self.signals.create(user_id=user_id, data=_create_data(name, chosen), dry_run=True)
            else:
                self.signals.check_import(OpenBowerSignalImport(name=name, webhook_url=spec.webhook_url))
        except ValidationError as exc:
            raise signal_data_refused(exc) from exc
        return name, None

    def _step(self, watch: Watch, step_id: str) -> WatchAction | None:
        """The watch's OpenBower step `step_id` points, or None for a new one."""
        if not step_id:
            return None
        if (step := self.watches.action_svc.find_watch_step(watch, _BOWER, step_id)) is None:
            raise NoSuchBowerStep(step_id)
        return step

    def _check_step(
        self,
        watch: Watch,
        spec: BowerConnectInput,
        chosen: ChosenColumns,
        *,
        step: WatchAction | None,
        current: BowerConfig | None,
    ) -> None:
        """The step's settings as its save will write them (`pointed_config`:
        a new step's, or the watch's own merged over its saved ones), checked
        by the step service's own checks: its timing, room in the chain and
        its place, its inputs given by the chain. The signal isn't made yet,
        so it's a stand-in id, and its column keys stand-ins (`c<index>`)."""
        stand_in = ResolvedSignal(
            signal_id=str(ulid.ulid()),
            label="",
            external_id=None,
            columns=[],
            column_map={f"c{index}": column.source for index, column in enumerate(chosen.columns)},
            unmatched_fields=[],
        )
        steps = self.watches.action_svc.list_for_path(str(watch.initial_path_id))
        try:
            config = pointed_config(spec, stand_in, current)
            if step is None:
                check_new_step(steps, _BOWER, merge_config(_BOWER, config.model_dump(mode="json"), None), spec.rank)
            elif step in steps:
                check_step_edit(
                    steps, step, build_watch_action_input(kind=_BOWER, config=config.model_dump(mode="json"))
                )
            else:
                raise NoSuchBowerStep(spec.step_id)  # removed since it was read
        except ChainFullError:
            raise  # its own code, as a step added to a full chain answers
        except PolicyError as exc:
            raise step_refused(exc) from exc
        except ValidationError as exc:
            raise step_settings_refused(exc) from exc

    # ── then the signal, made or read, and saved ───────────────────────

    def _made(self, label: str, chosen: ChosenColumns, *, user_id: str) -> ResolvedSignal:
        """A new signal with the chosen columns, made in OpenBower and saved,
        its columns keyed back to their sources (by label, each named once).
        Its name and columns were checked in the preflight."""
        saved = self.signals.create(
            user_id=user_id, data=_create_data(label, chosen), dry_run=False, next_step=_CONNECT_NEXT
        )
        keys = {column["label"]: column["key"] for column in saved.columns}
        signal = ResolvedSignal(
            signal_id=str(saved.id),
            label=saved.name,
            external_id=saved.external_id,
            columns=[connect_column(c.label, c.type, c.source, key=keys.get(c.label, "")) for c in chosen.columns],
            column_map={keys[c.label]: c.source for c in chosen.columns if c.label in keys},
            unmatched_fields=[],
        )
        if lacking := [c.label for c in chosen.columns if c.label not in keys]:
            logger.warning("bower connect: signal %s saved without columns %s", saved.id, lacking)
            raise StepNotSaved(signal.not_saved(f"OpenBower made it without {', '.join(lacking)}"), signal=signal)
        return signal

    # ── then the step ──────────────────────────────────────────────────

    def _save_step(
        self, watch: Watch, spec: BowerConnectInput, signal: ResolvedSignal, preflight: _Preflight
    ) -> WatchAction:
        """The step, sending to the saved signal: a new one added at `rank`,
        or the watch's own step pointed at it, which keeps its delivery timing
        (and every other setting) unless `spec` names one: only where it
        sends and its columns change. Refused now (a change meanwhile):
        `StepNotSaved`."""
        try:
            config = pointed_config(spec, signal, preflight.current)
            step_input = build_watch_action_input(kind=_BOWER, config=config.model_dump(mode="json"))
            if preflight.step is None:
                return self.watches.action_svc.add(path_id=watch.initial_path_id, action=step_input, rank=spec.rank)
            return self.watches.action_svc.set_config(preflight.step, spec=step_input)
        except (PolicyError, ConcurrentChainError) as exc:
            reason = str(exc)
        except WatchAction.NotUpdated:
            # The watch's own step deleted since the preflight read it: its save finds no row.
            reason = "the step was removed meanwhile"
        except ValidationError as exc:
            # The messages only: the error's own text quotes the config.
            reason = "; ".join(messages_of(exc))
        logger.warning("bower connect: signal %s saved, step not saved: %s", signal.signal_id, reason)
        raise StepNotSaved(signal.not_saved(reason), signal=signal)


def _create_data(name: str, chosen: ChosenColumns) -> OpenBowerSignalCreate:
    """A new signal as the signals create takes it: its name and its columns
    (each label and type). Raises pydantic's ValidationError for one it refuses."""
    columns = [OpenBowerSignalColumnSpec(label=c.label, type=c.type) for c in chosen.columns]
    return OpenBowerSignalCreate(name=name, columns=columns)


def _item_columns(options: StepInputsResponse) -> list[DerivedColumn]:
    """The item's fields a cell can hold, each with its column type, as the
    fields list gives them for an OpenBower step."""
    columns = []
    for option in options.item:
        if option.column_type is None:
            raise TypeError(f"the item field {option.field} has no column type for an OpenBower step")
        columns.append(DerivedColumn(field=option.field, label=option.label, type=str(option.column_type)))
    return columns


def _earlier_outputs(options: StepInputsResponse) -> list[StepOutput]:
    """The outputs of the steps that run before the step, in chain order."""
    return [
        StepOutput(step=other.step, field=field)
        for other in options.steps
        if not other.runs_after
        for field in other.fields
    ]


def _as_saved(signal: ResolvedSignal, saved: OpenBowerSignal) -> ResolvedSignal:
    """`signal` as saved in Settings | OpenBower: its id and name there."""
    return ResolvedSignal(
        signal_id=str(saved.id),
        label=saved.name,
        external_id=signal.external_id,
        columns=signal.columns,
        column_map=signal.column_map,
        unmatched_fields=signal.unmatched_fields,
    )
