"""`CheckDueConnectionsOperation(kind).run()`: ask the service of each of
`kind`'s connections whose turn has come (`report_due_at`: a new one at
once, then `CONNECTION_REPORT_REFRESH_SECONDS` after each check), soonest
due first (at most `CONNECTION_REPORT_BATCH_CONNECTIONS` a pass),
`CONNECTION_REPORT_CONCURRENCY` at once, and keep what each says
(`ConnectionReports.check_now`). A connection being checked already (its
lock held) is left to that check; one whose check fails, however, is
counted and waits its turn again, never ending this pass. Stopped (SIGTERM), the checks not yet started are dropped. The
background pass (`check_due_connections`) runs it."""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from enum import StrEnum
from typing import NamedTuple

from django.conf import settings
from django.db import connections

from openmagpie_schema.connection_kinds import keeps_report
from openmagpie_schema.connections import ConnectionKind

from ..models import Connection
from ..services import ConnectionGone, ConnectionService

logger = logging.getLogger("integrations")


class Checked(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    ALREADY_CHECKING = "already_checking"
    GONE = "gone"
    FAILED = "failed"


class CheckedCounts(NamedTuple):
    """How many of a pass's connections came out each way."""

    available: int = 0
    unavailable: int = 0
    already_checking: int = 0
    gone: int = 0
    failed: int = 0

    @classmethod
    def of(cls, outcomes: Iterable[Checked]) -> CheckedCounts:
        counted = Counter(outcomes)
        return cls(
            available=counted[Checked.AVAILABLE],
            unavailable=counted[Checked.UNAVAILABLE],
            already_checking=counted[Checked.ALREADY_CHECKING],
            gone=counted[Checked.GONE],
            failed=counted[Checked.FAILED],
        )


class CheckDueConnectionsOperation:
    def __init__(self, kind: ConnectionKind) -> None:
        if not keeps_report(kind):
            raise ValueError(f"{kind} connections keep no report to check")
        self.kind = kind

    def run(self) -> CheckedCounts:
        """How many of the due connections came out each way."""
        due = ConnectionService.Global.due_for_check(self.kind, limit=settings.CONNECTION_REPORT_BATCH_CONNECTIONS)
        if not due:
            return CheckedCounts()
        # On SIGTERM (a SystemExit while reading the results), `map` cancels the
        # checks not yet started, and the pool waits only for those running.
        with ThreadPoolExecutor(settings.CONNECTION_REPORT_CONCURRENCY, thread_name_prefix="connection-check") as pool:
            return CheckedCounts.of(pool.map(_check, due))


def _check(connection: Connection) -> Checked:
    """One connection checked, in its own thread (whose database
    connection it closes). One that failed is put back as just checked, so
    it waits its turn rather than heading every pass."""
    reports = ConnectionService(account_id=str(connection.account_id)).reports
    try:
        read = reports.check_now(connection, due_only=True)
    except ConnectionGone:
        return Checked.GONE  # deleted since the pass read it: nothing to keep
    except Exception:
        # Deliberate blanket catch, as process_due_runs._safe_drain: one
        # connection's failure (the database, the lock's cache backend, a bug)
        # never ends the pass, and it waits its turn instead of heading every
        # later one. A connection that can't be used isn't a failure: its check
        # keeps it unreachable with why. A stop (SystemExit) still ends the pass.
        logger.warning("connection check failed for connection=%s", connection.id, exc_info=True)
        reports.postpone(connection)
        return Checked.FAILED
    finally:
        connections.close_all()
    if read.checking:
        return Checked.ALREADY_CHECKING
    return Checked.AVAILABLE if read.report is not None and read.report.available else Checked.UNAVAILABLE
