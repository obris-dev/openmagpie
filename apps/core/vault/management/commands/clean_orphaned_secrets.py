"""Delete the secrets nothing points at any more: what a save or a delete
that failed partway leaves behind (the vault is written as its own store, so
an owner's secret goes in before its row, and out after it). Only secrets
older than an hour are looked at, so a save still in flight is never swept.

Scheduled (daily up-jobs ticker / cron). SingleFlightCommand so a slow sweep
is never doubled up."""

import logging
from typing import Any

from common.commands import SingleFlightCommand
from vault.services import SecretService

logger = logging.getLogger("vault")


class Command(SingleFlightCommand):
    help = "Delete secrets nothing points at any more (older than an hour)."

    def handle(self, *args: Any, **options: Any) -> None:
        deleted = SecretService.Global.discard_orphans()
        logger.info("orphaned secrets cleared: %s", deleted)
        self.stdout.write(f"Deleted {deleted} orphaned secret(s).")
