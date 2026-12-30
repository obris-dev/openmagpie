"""Check the connections whose kept report is due, of every kind that keeps
one (`report` in the schema's `CONNECTION_KINDS`: the LLM's and Slack's), so
each one's state shows without calling its service. Scheduled every minute
(`apps/core/crontab`, `make up-jobs`; cron in production); it calls only
the connections whose turn has come (`report_due_at`: a new one at once,
then `CONNECTION_REPORT_REFRESH_SECONDS` (15 minutes) after each check), soonest
due first, at most
`CONNECTION_REPORT_BATCH_CONNECTIONS` (50) a kind a pass.
SingleFlightCommand, so a pass that outruns the interval isn't doubled up.
"""

import logging
from typing import Any

from common.commands import SingleFlightCommand
from integrations.operations.check_due import CheckDueConnectionsOperation
from openmagpie_schema.connection_kinds import keeps_report
from openmagpie_schema.connections import ConnectionKind

logger = logging.getLogger("integrations")


class Command(SingleFlightCommand):
    help = "Check the connections whose report is due, and keep what each says."

    def handle(self, *args: Any, **options: Any) -> None:
        for kind in (kind for kind in ConnectionKind if keeps_report(kind)):
            done = CheckDueConnectionsOperation(kind).run()
            logger.info(
                "%s connections checked: %d available, %d unavailable, %d already being checked, %d gone, %d failed",
                kind.value,
                done.available,
                done.unavailable,
                done.already_checking,
                done.gone,
                done.failed,
            )
