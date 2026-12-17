"""A step this magpie can't read: its settings are in a shape newer than
this version knows (`config_unreadable`, read by the shared wire models), so
it shows with none. Said, not hidden, on a read; refused on any edit of it,
as the edit would start from, or replace, settings this version can't see.
Either way the hint is to upgrade."""

from __future__ import annotations

import json
from typing import NoReturn

import typer

from ... import console
from ...api.watch import WatchActionWire, WatchView

UPGRADE_HINT = "Are you on the latest? Run `magpie upgrade`."


def newer_step(action_id: str) -> str:
    return f"This magpie can't read step {action_id}'s settings: they're newer than this version."


def say_newer_step(action_id: str) -> None:
    """On a read: what this version can't show, and the way to see it."""
    console.warn(newer_step(action_id))
    console.hint(UPGRADE_HINT)


def refuse_newer_step(action_id: str) -> NoReturn:
    """On an edit: refused before anything is sent, with the way to do it."""
    console.error(newer_step(action_id))
    console.hint(UPGRADE_HINT)
    raise typer.Exit(code=1)


def _marked(step: WatchActionWire) -> dict:
    """A step as `--jsonl` prints it, with `config_unreadable: true` when this
    version couldn't read its config, so a script can tell that `null` from
    a stored config that's corrupt (the flag is never on the wire)."""
    dumped = step.model_dump(mode="json")
    if step.config_unreadable:
        dumped["config_unreadable"] = True
    return dumped


def step_json(step: WatchActionWire) -> str:
    return json.dumps(_marked(step), separators=(",", ":"), ensure_ascii=False)


def watch_json(watch: WatchView) -> str:
    dumped = watch.model_dump(mode="json")
    dumped["actions"] = [_marked(step) for step in watch.actions]
    return json.dumps(dumped, separators=(",", ":"), ensure_ascii=False)
