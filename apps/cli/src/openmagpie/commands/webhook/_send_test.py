"""`magpie webhook test`: send a sample delivery to a saved webhook and say
what came back (`report_test`, as `magpie watch action test` says it)."""

from __future__ import annotations

import typer

from ...context import app_ctx
from .._shared import _handle_api_errors
from .._shared.send_result import report_test
from ._apps import webhook_app
from ._crud import _edit_seed


@webhook_app.command("test")
@_handle_api_errors
def test(webhook_id: str = typer.Argument(..., help="Webhook id.")) -> None:
    """Send a sample delivery to a saved webhook. Exits 1 when it didn't get a 2xx."""
    ac = app_ctx()
    webhook = ac.api.webhook.get(webhook_id)
    result = ac.api.webhook.test({**_edit_seed(webhook), "webhook_id": webhook_id})
    report_test(webhook.name, result)
