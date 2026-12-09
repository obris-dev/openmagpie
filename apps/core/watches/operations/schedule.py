"""run_due_at: when a new run of a step is due. Every path that queues runs
(the trigger, the chain advance, a backfill) asks it, so a digest step's runs
always join its window instead of going out one by one.
"""

from __future__ import annotations

from datetime import datetime

from openmagpie_schema.watch_actions import DeliveryConfigBase
from watches.models import WatchAction
from watches.registry import load_config
from watches.services import WatchDigestWindowService


def run_due_at(action: WatchAction, *, now: datetime) -> datetime:
    """When a new run of `action` is due: `now` for an instant step; for a
    digest delivery, its window's close, opening the window first. The open
    window is what makes the drain leave the runs to the digest flush
    (`claim_due` skips a windowed step's runs), so it must exist before they
    land. Call inside a transaction: the window row is locked
    (`WatchDigestWindowService.open_window`)."""
    config = load_config(action)
    if isinstance(config, DeliveryConfigBase) and config.is_digest():
        return WatchDigestWindowService(account_id=str(action.account_id)).open_window(
            str(action.id), interval_seconds=config.digest_interval_seconds, now=now
        )
    return now
