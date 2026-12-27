"""`magpie feed pause | resume`: stop / restart a feed's syncing.

A paused feed keeps its config, sources, and stored items; the server just stops
polling it (the poll pass skips inactive feeds). Imported by the package __init__
for the verb-registration side effect.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime

import typer
from pydantic import ValidationError

from openmagpie_schema.feed_change import FeedChangeInput
from openmagpie_schema.run_windows import resolve_window_value

from ... import console
from ...context import app_ctx
from ...http import ApiError
from .._shared import _handle_api_errors, _ts, window_value_grammar
from ._apps import feed_app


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
    the next poll collects the posts since then too (on a running feed it
    just moves them); it asks first (`--yes` skips that, and piped input
    needs it)."""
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
    try:
        change = FeedChangeInput(is_active=True, resync_from=from_)
    except ValidationError as exc:
        raise typer.BadParameter(exc.errors()[0]["msg"], param_hint="--from") from None
    api = app_ctx().api.feed
    if not yes:
        if not sys.stdin.isatty():
            console.warn(f"Piped input: can't prompt. Re-run with --yes to resync it from {from_}.")
            raise typer.Exit(code=1)
        feed = api.get(feed_id, with_sources=False)
        noun = "source" if feed.source_count == 1 else "sources"
        # A running feed only moves its sources; a paused one resumes too.
        verb = f"Move {feed.name}'s" if feed.is_active else f"Resume {feed.name} and move its"
        if not typer.confirm(f"{verb} {feed.source_count} {noun} to {from_}?"):
            console.warn("Aborted.")
            raise typer.Exit(code=1)
    try:
        detail = api.change(feed_id, change)
    except ApiError as exc:
        # A refused time: say it under the flag that was typed.
        refused = exc.body.get("resync_from") if exc.status == 400 and isinstance(exc.body, dict) else None
        if not isinstance(refused, list) or not refused:
            raise
        raise typer.BadParameter(" ".join(str(line) for line in refused), param_hint="--from") from None
    # Said the same whether it was paused (resumed) or already running (moved).
    if detail.resynced_to is None:
        # An older server takes the resume without `resync_from`: from now.
        console.warn(
            f"Feed {detail.name} ({detail.id}) is running, but its sources weren't moved. To collect the posts it "
            f"missed, run `magpie feed source seek --feed {feed_id} --to {from_}`."
        )
        raise typer.Exit(code=1)
    console.success(
        f"Feed {detail.name} ({detail.id}) is running; its sources collect again from {_ts(detail.resynced_to)}."
    )
