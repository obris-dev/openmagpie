"""`magpie watch pause | start`: stop / start a watch's triggering (`resume`
stays as a hidden alias of `start`).

A paused watch keeps its action chain and run history; the trigger pass just stops
running it (it iterates only active watches). Imported by the package __init__ for
the verb-registration side effect.
"""

from __future__ import annotations

import sys

import typer
from pydantic import ValidationError

from openmagpie_schema.watch import WATCH_OCCURRED_SINCE_MAX_HOURS, WatchChangeInput

from ... import console
from ...context import app_ctx
from .._shared import _abort_union_validation_error, _handle_api_errors
from ..backfill import _preview_or_abort
from ._apps import watch_app


@watch_app.command("pause")
@_handle_api_errors
def pause(watch_id: str = typer.Argument(..., help="Watch id to pause.")) -> None:
    """Pause a watch: the trigger pass stops running it until you `start` it.
    The action chain and run history are kept; only triggering stops."""
    detail = app_ctx().api.watch.set_active(watch_id, is_active=False)
    console.success(f"Paused watch {detail.name} ({detail.id}); it won't run until it's started again.")


@watch_app.command("start")
@_handle_api_errors
def start(
    watch_id: str = typer.Argument(..., help="Watch id to start."),
    occurred_since: str | None = typer.Option(
        None,
        "--occurred-since",
        help=(
            "Also run it over the items its feeds already have from this long ago "
            f"(90m, 2h, 1d; up to {WATCH_OCCURRED_SINCE_MAX_HOURS}h), skipping any it already ran on. "
            "Only on a paused watch."
        ),
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", "-n", help="With --occurred-since: show how many items it would queue, and don't start it."
    ),
    yes: bool = typer.Option(
        False, "--yes", "-y", help="With --occurred-since: skip the confirmation prompt. Required for piped input."
    ),
) -> None:
    """Start a paused watch: the trigger pass runs it on feed items collected
    from now on (items collected while it was paused are skipped). With
    `--occurred-since` it also runs on the items its feeds already have from up
    to a day back, leaving out the ones it already ran on. A running watch
    refuses `--occurred-since`: pause it first, or create it with
    `is_active: false`. As `backfill submit`, it shows how many items it
    would queue and asks first (`--yes` skips that, and piped input needs it;
    `--dry-run` shows the count and stops).

    To go further back, backfill its first action:
    `magpie backfill submit --action <action-id> --occurred-since 2d`."""
    try:
        change = WatchChangeInput(is_active=True, occurred_since=occurred_since)
    except ValidationError as exc:
        _abort_union_validation_error(exc, header="Validation error:")
    if dry_run:
        if change.occurred_since is None:
            raise typer.BadParameter(
                "goes with --occurred-since: a plain start has nothing to preview", param_hint="--dry-run"
            )
        if _earlier_count(watch_id, change.occurred_since) is None:
            console.warn("This watch has no steps: add one first.")
        console.log("Dry run only. Nothing was started or queued.")
        return
    if change.occurred_since is not None and not yes:
        _confirm_earlier(watch_id, change.occurred_since)
    detail = app_ctx().api.watch.change(watch_id, change)
    console.success(f"Started watch {detail.name} ({detail.id}); it runs on items collected from now on.")
    if occurred_since is None:
        return
    if detail.backfill_id is None:
        first = detail.actions[0].id if detail.actions else "<action-id>"
        console.warn(
            "The server didn't queue the earlier items: it's older than this magpie. Update it, or run "
            f"`magpie backfill submit --action {first} --occurred-since {change.occurred_since}`."
        )
        raise typer.Exit(1)
    console.success(f"Queued its items from the last {change.occurred_since}: backfill {detail.backfill_id}.")
    console.log(f"Check progress:  magpie backfill status {detail.backfill_id}")


def _confirm_earlier(watch_id: str, occurred_since: str) -> None:
    """A start with earlier items queues runs (LLM-cost on a filter step), as
    `backfill submit` does, so it asks first the same way: refused off a TTY,
    else the count of items it would queue, then a prompt."""
    if not sys.stdin.isatty():
        console.warn("Piped input: can't prompt. Re-run with --yes to start it and queue its earlier items.")
        raise typer.Exit(code=1)
    name = _earlier_count(watch_id, occurred_since)
    if name is None:
        return  # Nothing to count: the start itself says to add a step.
    if not typer.confirm(f"Start {name} and queue them?"):
        console.warn("Aborted.")
        raise typer.Exit(code=1)


def _earlier_count(watch_id: str, occurred_since: str) -> str | None:
    """Print how many items a start with earlier items would run its first step
    on; the watch's name, or None (and nothing printed) when it has no steps."""
    api = app_ctx().api.watch
    watch = api.get(watch_id)
    if not watch.actions:
        return None
    # The same additive window the start queues: up to now, items with no run
    # on the first step yet.
    windows = {"occurred_since": occurred_since}
    preview = _preview_or_abort(api, watch.actions[0].id, replace=False, windows=windows)
    noun = "item" if preview.would_enqueue == 1 else "items"
    console.log(f"Its first step would run on {preview.would_enqueue} {noun} from the last {occurred_since}.")
    return watch.name


# The command's earlier name, kept so scripts written for it still work.
watch_app.command("resume", hidden=True)(start)
