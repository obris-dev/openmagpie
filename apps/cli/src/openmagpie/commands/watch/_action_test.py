"""`magpie watch action test`: send a test from a webhook, OpenBower or Slack step,
as saved, and say what came back (`report_test`, as `magpie webhook
test` says it): `Test sent to Hiring leads (sg1) | HTTP 200 | 1 row added | 180 ms`."""

from __future__ import annotations

import typer

from openmagpie_schema.watch import WatchActionWire

from ...context import app_ctx
from .._shared import _handle_api_errors
from .._shared.send_result import report_test
from ._apps import action_app
from ._render import resource_label


@action_app.command("test")
@_handle_api_errors
def action_test(action_id: str = typer.Argument(..., help="Action id (from `magpie watch action list`).")) -> None:
    """Send a test from a webhook, OpenBower or Slack step, as saved: the
    watch's newest item (a sample when it has none) through its fields or
    columns. An OpenBower test adds a row to the signal each time; a Slack test
    posts a card marked as a test. Exits 1 when it didn't get a 2xx, or Slack
    refused it."""
    ac = app_ctx()
    step = ac.api.watch.get_action(action_id)
    result = ac.api.watch.test_action(action_id)
    report_test(_step_name(step), result)


def _step_name(step: WatchActionWire) -> str:
    """Where the step sends, as a line names it: its saved webhook, signal or
    connection (by the name the server gives it when its settings are newer than this
    CLI reads), else the action itself."""
    return resource_label(step) or step.resource_name or f"action {step.id} ({step.kind})"
