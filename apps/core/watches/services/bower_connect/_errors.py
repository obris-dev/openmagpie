"""Why a bower connect did not complete on the watch's side. What OpenBower
refused comes from the integration (`integrations.openbower.exceptions`
`SignalError`s), and a connection that can't be used is
`integrations.services.ConnectionNeeded`; the HTTP status and body each
answers with are the view's (`watches/views/bower.py`)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import ValidationError

from common.pydantic_errors import loc_to_path
from watches.policy import PolicyError

from ..watches._step_input_checks import StepInputError

if TYPE_CHECKING:
    from ._resolve import ResolvedSignal


class BowerConnectError(Exception):
    """A connect that did not complete. The message is operator-facing and
    never carries the key or a webhook URL. `errors`, when the refusal is
    about the body's own fields, keys each message by its path in the body
    (`step_id`, `columns[2].source`, the grammar every refusal uses), as a
    form shows it; the view answers it
    (`watches/views/bower.py`: a 400, `StepNotSaved` a 409)."""

    def __init__(self, message: str, *, errors: dict[str, list[str]] | None = None) -> None:
        super().__init__(message)
        self.errors = errors

    @classmethod
    def at(cls, path: str, message: str) -> BowerConnectError:
        """A refusal of the body's field at `path`."""
        return cls(message, errors={path: [message]})


class NoItemFields(BowerConnectError):
    pass


class NoSuchBowerStep(BowerConnectError):
    """`step_id` isn't one of the watch's OpenBower steps."""

    def __init__(self, step_id: str) -> None:
        message = f"this watch has no OpenBower step {step_id}: leave `step_id` out to add a new one"
        super().__init__(message, errors={"step_id": [message]})


class StepSettingsUnreadable(BowerConnectError):
    """The watch's own step `step_id` names has saved settings this server
    can't read, so it can't start from them (the coded
    `step_settings_unreadable`, as a test from it is)."""

    def __init__(self) -> None:
        super().__init__(
            "This step's saved settings don't pass this server's checks, so it can't be pointed at a signal. "
            "Save the step again, or leave `step_id` out to add a new one."
        )


class StepNotSaved(BowerConnectError):
    """The signal is saved in Settings | OpenBower, but the step wasn't
    (`signal`, and its id here `signal_id`, so a client points the step at
    it rather than making another)."""

    def __init__(self, message: str, *, signal: ResolvedSignal) -> None:
        if signal.signal_id is None:
            raise ValueError("StepNotSaved is for a signal that's saved: this one has no id")
        super().__init__(message)
        self.signal = signal
        self.signal_id: str = signal.signal_id


# The step's settings a body names itself, so a refusal of one goes under it.
_BODY_TIMING = frozenset({"delivery", "digest_interval_seconds"})


def messages_of(exc: ValidationError) -> list[str]:
    """`exc`'s messages as a person reads them, without Pydantic's prefix."""
    return [error["msg"].removeprefix("Value error, ") for error in exc.errors()]


def step_refused(exc: PolicyError) -> BowerConnectError:
    """What the step's save would refuse, refused before anything is made:
    an output no step gives under its column's source (the stand-in key
    `c<index>` is the column's place in the body), a timing under its own
    field, anything else (a full chain) the whole step's."""
    if isinstance(exc, StepInputError) and (index := exc.path.removeprefix("columns.c")).isdigit():
        return BowerConnectError.at(loc_to_path(("columns", int(index), "source")), str(exc))
    if exc.field in _BODY_TIMING:
        return BowerConnectError.at(exc.field, str(exc))
    return BowerConnectError(str(exc))


def step_settings_refused(exc: ValidationError) -> BowerConnectError:
    """The step's settings refused as its save would refuse them: a timing
    under its own field, too many columns under `columns`, anything else the
    whole step's (said without the config, which the error's text quotes)."""
    errors: dict[str, list[str]] = {}
    for error, message in zip(exc.errors(), messages_of(exc), strict=True):
        head = str(error["loc"][0]) if error["loc"] else ""
        path = head if head in _BODY_TIMING or head == "columns" else ""
        errors.setdefault(path, []).append(message)
    keyed = {path: messages for path, messages in errors.items() if path}
    return BowerConnectError("; ".join(messages_of(exc)), errors=keyed or None)


def signal_data_refused(exc: ValidationError) -> BowerConnectError:
    """A signal's name, columns or webhook URL that the signals create or
    import refuses, each under the body's own field (the same names: `name`,
    `webhook_url`, `columns[i].label`)."""
    errors: dict[str, list[str]] = {}
    for error in exc.errors():
        loc = error["loc"]
        if loc[:1] in (("name",), ("webhook_url",)):
            path = str(loc[0])
        elif loc[:1] == ("columns",) and len(loc) > 1:
            path = loc_to_path(("columns", loc[1], "label"))
        else:
            path = "columns"
        errors.setdefault(path, []).append(error["msg"].removeprefix("Value error, "))  # as messages_of
    return BowerConnectError("; ".join(message for messages in errors.values() for message in messages), errors=errors)
