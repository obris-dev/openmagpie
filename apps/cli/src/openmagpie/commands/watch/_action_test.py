"""`magpie watch action test`: send a test from a saved webhook or OpenBower
step, as saved, and say what came back, one line (as the step drawer's test
line): `Test sent to Hiring leads (sg1) | HTTP 200 | 1 row | 180 ms`."""

from __future__ import annotations

import typer

from openmagpie_schema.watch import StepTestResponse, WatchActionWire

from ... import console
from ...context import app_ctx
from .._shared import _handle_api_errors
from ._apps import action_app
from ._render import resource_label


@action_app.command("test")
@_handle_api_errors
def test(action_id: str = typer.Argument(..., help="Action id.")) -> None:
    """Send a test from a saved webhook or OpenBower step, as saved: the watch's
    newest item through its fields or columns. An OpenBower test adds a row to
    the signal each time. Exits 1 when it didn't get a 2xx."""
    ac = app_ctx()
    step = ac.api.watch.get_action(action_id)
    result = ac.api.watch.test_action(action_id)
    name = _step_name(step)
    said = _said(result)
    if result.ok:
        console.success(f"Test sent to {name} | {said}")
        return
    console.error(f"Test failed for {name} | {said}")
    raise typer.Exit(code=1)


def _step_name(step: WatchActionWire) -> str:
    """Where the step sends, as a line names it: its saved webhook or signal,
    else the step itself."""
    return resource_label(step) or f"step {step.id} ({step.kind})"


def _said(result: StepTestResponse) -> str:
    """What came back, joined by `|`: the status, the step's words and the
    receiver's for a refusal, the rows it took, how long it took."""
    rows = "1 row" if result.accepted == 1 else f"{result.accepted} rows"
    return " | ".join(
        part
        for part in (
            f"HTTP {result.http_status}" if result.http_status is not None else "",
            result.error or "",
            result.detail or "",
            rows if result.accepted is not None else "",
            f"{result.duration_ms} ms",
        )
        if part
    )
