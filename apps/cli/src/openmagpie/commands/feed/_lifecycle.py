"""`magpie feed pause | resume`: stop / restart a feed's syncing.

A paused feed keeps its config, sources, and stored items; the server just stops
polling it (the poll pass skips inactive feeds). Imported by the package __init__
for the verb-registration side effect.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime

import typer

from openmagpie_schema.run_windows import resolve_window_value

from ... import console
from ...context import app_ctx
from .._shared import _handle_api_errors, window_value_grammar
from ._apps import feed_app
from ._source_seek import _seek_line


@feed_app.command("pause")
@_handle_api_errors
def pause(feed_id: str = typer.Argument(..., help="Feed id to pause.")) -> None:
    """Pause a feed: the server stops polling its sources until you `resume` it.
    Config, sources, and stored items are kept; only the sync stops."""
    detail = app_ctx().api.feed.set_active(feed_id, is_active=False)
    console.success(f"Paused feed {detail.name} ({detail.id}); the server will stop polling its sources.")


@feed_app.command("resume")
@_handle_api_errors
def resume(
    feed_id: str = typer.Argument(..., help="Feed id to resume."),
    from_: str | None = typer.Option(
        None,
        "--from",
        help=(
            f"Also collect its posts again from this time: {window_value_grammar(with_floor=True)}. "
            "`oldest` is the feed's retention floor; nothing older than that."
        ),
    ),
    yes: bool = typer.Option(
        False, "--yes", "-y", help="With --from: skip the confirmation prompt. Required for piped input."
    ),
) -> None:
    """Resume a paused feed: the server polls its sources again on its cadence,
    starting from now (posts published while it was paused are skipped). With
    `--from` it resumes and moves every source to that time in one step, so
    the next poll collects the posts since then too; it asks first (`--yes`
    skips that, and piped input needs it)."""
    if from_ is None:
        detail = app_ctx().api.feed.set_active(feed_id, is_active=True)
        console.success(f"Resumed feed {detail.name} ({detail.id}); polling continues from now on its cadence.")
        return
    try:
        # Format only: the server resolves the value (and `oldest`) on its clock.
        now = datetime.now(UTC)
        resolve_window_value(from_, now=now, floor=now)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--from") from None
    api = app_ctx().api.feed
    if not yes:
        if not sys.stdin.isatty():
            console.warn(f"Piped input: can't prompt. Re-run with --yes to resume it from {from_}.")
            raise typer.Exit(code=1)
        feed = api.get(feed_id)
        noun = "source" if feed.source_count == 1 else "sources"
        if not typer.confirm(f"Resume {feed.name} and move its {feed.source_count} {noun} to {from_}?"):
            console.warn("Aborted.")
            raise typer.Exit(code=1)
    result = api.seek_sources(feed_id, to=from_, dry_run=False, resume=True)
    console.success(f"Resumed feed {feed_id}; {_seek_line('moved', result)}")
