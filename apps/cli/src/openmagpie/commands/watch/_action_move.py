"""`magpie watch action move <id> --rank N`: move one step to another place
in its watch's chain. The steps between shift by one; each keeps its id,
settings and runs. As `add` and `edit`, it shows the server's dry run first
("Would move action <id>:" and the step at its new rank), then asks, then
moves. The server refuses an order that puts a step above a step whose
values it takes, or below one that takes its values, in its own words
("Refused: Step 3 (webhook) takes 'company' from Step 1 (extract), which has
to run before it")."""

from __future__ import annotations

import typer

from ... import console
from ...context import app_ctx
from .._shared import _handle_api_errors
from ._actions import ACTION_CHANGE, _run_action_mutation
from ._apps import action_app


@action_app.command("move")
@_handle_api_errors
def action_move(
    action_id: str = typer.Argument(..., help="Action id (from `magpie watch action list`)."),
    rank: int = typer.Option(..., "--rank", "-r", min=0, help="Its place once moved, 0-based (0 = the first step)."),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Validate server-side and show the result, then stop."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt. Required for piped input."),
) -> None:
    """Move one action to `--rank` in its watch's chain, by its own id. A step
    whose settings are newer than this CLI reads can still be moved: a move
    sends no settings."""
    api = app_ctx().api.watch
    moved = _run_action_mutation(
        lambda dr: api.move_action(action_id, rank, dry_run=dr),
        change=ACTION_CHANGE["MOVE"],
        dry_run=dry_run,
        yes=yes,
    )
    if moved is not None:
        console.success(f"Moved action {moved.id} ({moved.kind}, rank {moved.rank})")
