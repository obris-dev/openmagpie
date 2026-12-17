"""`magpie webhook test`: send a sample delivery to a saved webhook and say
what came back, one line (as the Settings drawer's test line)."""

from __future__ import annotations

import typer

from ... import console
from ...context import app_ctx
from .._shared import _handle_api_errors
from ._apps import webhook_app
from ._crud import _edit_seed


@webhook_app.command("test")
@_handle_api_errors
def test(webhook_id: str = typer.Argument(..., help="Webhook id.")) -> None:
    """Send a sample delivery to a saved webhook. Exits 1 when it didn't get a 2xx."""
    ac = app_ctx()
    webhook = ac.api.webhook.get(webhook_id)
    result = ac.api.webhook.test({**_edit_seed(webhook), "webhook_id": webhook_id})
    said = " | ".join(
        part
        for part in (
            f"HTTP {result.http_status}" if result.http_status is not None else "",
            result.error or "",
            f"{result.duration_ms} ms",
        )
        if part
    )
    if result.ok:
        console.success(f"Test sent to {webhook.name} | {said}")
        return
    console.error(f"Test failed for {webhook.name} | {said}")
    raise typer.Exit(code=1)
