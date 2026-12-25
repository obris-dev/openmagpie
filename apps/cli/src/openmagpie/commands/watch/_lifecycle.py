"""`magpie watch pause | start`: stop / start a watch's triggering (`resume`
stays as a hidden alias of `start`).

A paused watch keeps its action chain and run history; the trigger pass just stops
running it (it iterates only active watches). Imported by the package __init__ for
the verb-registration side effect.
"""

from __future__ import annotations

import typer
from pydantic import ValidationError

from openmagpie_schema.watch import WATCH_JUDGE_SINCE_MAX_HOURS, WatchChangeInput

from ... import console
from ...context import app_ctx
from .._shared import _abort_union_validation_error, _handle_api_errors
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
    judge_since: str | None = typer.Option(
        None,
        "--judge-since",
        help=(
            "Also run it over the items its feeds already have from this long ago "
            f"(90m, 2h, 1d; up to {WATCH_JUDGE_SINCE_MAX_HOURS}h), skipping any it already ran on."
        ),
    ),
) -> None:
    """Start a watch, a new one or a paused one: the trigger pass runs it on
    feed items collected from now on (items collected while it was paused are
    skipped), and with `--judge-since` on the items its feeds already have
    from up to a day back too, the ones it already ran on left out.

    To go further back, backfill its first action:
    `magpie backfill submit --action <action-id> --occurred-since 2d`."""
    try:
        change = WatchChangeInput(is_active=True, judge_since=judge_since)
    except ValidationError as exc:
        _abort_union_validation_error(exc, header="Validation error:")
    detail = app_ctx().api.watch.change(watch_id, change)
    console.success(f"Started watch {detail.name} ({detail.id}); it runs on items collected from now on.")
    if judge_since is None:
        return
    if detail.backfill_id is None:
        first = detail.actions[0].id if detail.actions else "<action-id>"
        console.warn(
            "The server didn't queue the earlier items: it's older than this magpie. Update it, or run "
            f"`magpie backfill submit --action {first} --occurred-since {change.judge_since}`."
        )
        return
    console.success(f"Queued its items from the last {change.judge_since}: backfill {detail.backfill_id}.")
    console.log(f"Check progress:  magpie backfill status {detail.backfill_id}")


# The command's earlier name, kept so scripts written for it still work.
watch_app.command("resume", hidden=True)(start)
