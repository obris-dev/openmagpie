"""A step this magpie can't read: its settings are in a shape newer than
this version knows (`config_unreadable`, read by the shared wire models), so
it shows with none. Said, not hidden, on a read; refused on any edit of it,
as the edit would start from, or replace, settings this version can't see.
Either way the hint is to upgrade."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from typing import Any, NoReturn

import typer

from ... import console
from ...api.watch import WatchActionWire, WatchApi, WatchView

UPGRADE_HINT = "Are you on the latest? Run `magpie upgrade`."


def newer_step(action_id: str) -> str:
    return f"This magpie can't read step {action_id}'s settings: they're newer than this version."


def say_newer_step(action_id: str) -> None:
    """On a read: what this version can't show, and the way to see it."""
    console.warn(newer_step(action_id))
    console.hint(UPGRADE_HINT)


def say_newer_steps(steps: Iterable[WatchActionWire]) -> None:
    """Under a list of steps: each one this version can't read, then the
    hint once."""
    newer = [step.id for step in steps if step.config_unreadable]
    for action_id in newer:
        console.warn(newer_step(action_id))
    if newer:
        console.hint(UPGRADE_HINT)


def refuse_newer_step(action_id: str) -> NoReturn:
    """On an edit of one step: refused before anything is sent, with the way
    to do it."""
    _refuse(f"Can't edit step {action_id}: this magpie can't read its settings, which are newer than this version.")


def refuse_newer_watch(watch_id: str, steps: list[WatchActionWire]) -> NoReturn:
    """On a whole-watch edit holding steps it can't read: refused, naming
    each, since the edit would replace settings this version can't see."""
    ids = ", ".join(step.id for step in steps)
    which = f"step {ids}'s settings, which are" if len(steps) == 1 else f"the settings of steps {ids}, which are"
    _refuse(f"Can't edit watch {watch_id}: this magpie can't read {which} newer than this version.")


def _refuse(message: str) -> NoReturn:
    console.error(message)
    console.hint(UPGRADE_HINT)
    raise typer.Exit(code=1)


def editable_step(
    api: WatchApi, action_id: str, *, check_first: Callable[[WatchActionWire], None] | None = None
) -> WatchActionWire:
    """The step an edit starts from, read once; refused before anything is
    sent when this version can't read its settings. Every edit of one step
    reads it here. `check_first` refuses an edit the step can never take
    whatever its settings (an auth change on a log step: its kind reads even
    when its settings don't), before the upgrade hint, which wouldn't help."""
    step = api.get_action(action_id)
    if check_first is not None:
        check_first(step)
    if step.config_unreadable:
        refuse_newer_step(action_id)
    return step


def step_record(step: WatchActionWire) -> dict[str, Any]:
    """A step as `--jsonl` prints it (a JSON-able dump), with `config_unreadable: true` when this
    version couldn't read its config, so a script can tell that `null` from
    a stored config that's corrupt (the flag is never on the wire)."""
    dumped = step.model_dump(mode="json")
    if step.config_unreadable:
        dumped["config_unreadable"] = True
    return dumped


def step_json(step: WatchActionWire) -> str:
    return json.dumps(step_record(step), separators=(",", ":"), ensure_ascii=False)


def watch_json(watch: WatchView) -> str:
    dumped = watch.model_dump(mode="json")
    dumped["actions"] = [step_record(step) for step in watch.actions]
    return json.dumps(dumped, separators=(",", ":"), ensure_ascii=False)
