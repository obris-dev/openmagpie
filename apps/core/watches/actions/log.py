"""LogAction: write feed items to the server log (kind=`log`).

The simplest delivery: render a one-line summary per item under the config's
`prefix` and log it (instant = one line, digest = a numbered block). Naturally
idempotent (re-logging on a retry is harmless), so it always SUCCEEDS unless
its own config is invalid. Makes no HTTP call, so it returns a plain
`ActionResult` (not an `OutboundActionResult`) and records no delivery row.
"""

from __future__ import annotations

import logging

from openmagpie_schema.watch_actions import LogConfig, LogResult
from openmagpie_schema.watch_enums import WatchActionKind, WatchActionRunState
from watches import run_messages
from watches.models import WatchAction

from ._config import load_typed
from .protocol import Action, ActionContext, ActionItem, ActionResult

logger = logging.getLogger("watches")


class LogAction(Action):
    """Logs items under the configured prefix ; always SUCCEEDS. Instant logs
    one line, digest a numbered block."""

    kind = WatchActionKind.LOG.value
    # Writing the log is where the watch's matches end up: a delivery
    # (`protocol.is_delivery`), with no receiver to Send a test to.
    is_delivery = True

    def run(self, action: WatchAction, *, items: list[ActionItem], context: ActionContext) -> ActionResult:
        config = load_typed(action, LogConfig, log_label="log")
        if config is None:
            return ActionResult(state=WatchActionRunState.ERRORED, error=run_messages.CONFIG_INVALID)
        if len(items) == 1:
            rendered = _render(config, items[0].inputs)
        else:
            lines = [f"{_render(config, it.inputs)} ({i + 1}/{len(items)})" for i, it in enumerate(items)]
            rendered = f"{config.prefix} digest of {len(items)}:\n" + "\n".join(lines)
        logger.info(rendered)
        # No HTTP call -> a plain ActionResult, so no WatchActionDelivery row.
        return ActionResult(
            state=WatchActionRunState.SUCCEEDED, result=LogResult(rendered=rendered).model_dump(mode="json")
        )


def _render(config: LogConfig, inputs: dict) -> str:
    """One-line item summary under the prefix: the item's inputs (its input
    map read, or every field). Empty values are skipped so the line stays
    tight."""
    shown = " | ".join(f"{key}={value}" for key, value in inputs.items() if value)
    return f"{config.prefix} {shown}".rstrip()
