"""What each connection's service last reported: whether it answered and,
per kind, what it lists (an LLM's models; `openmagpie_schema.
connection_reports`), kept on its row (`Connection.reported`, when in its
own `reported_at`) so a read never calls the service. It's a record of a moment, never a
decision: runs call their connection whatever it says, and it goes when its
connection does. Two exceptions: a step save refuses a new model choice the
last complete list doesn't hold (`watches`' `model_refusal`), and an edit
refuses a Slack token for another workspace than the one its last check
reached (`service_id`); with no report, neither refuses anything.

Written by a save (its check: in a create's insert, and right after an
edit, only if no other write came between), the background pass
(`check_due_connections`, in `report_due_at` order: a new row at once, then
a refresh after each check), a run whose LLM call can't connect or connects
again, and Check now. A check in flight holds the connection's lock
(`connection_check_lock`), so two checks of one connection don't run at
once; it lapses on its own if a worker dies mid-check. A report write is a
column-only update that leaves `updated_at` alone (an edit never reads as
changed meanwhile), fenced on the row's version (`updated_at`) as its writer
read it: a check's answer, or a run's, is kept only while the row is still
the one it was learned from, so an edit made meanwhile (new settings, or a
key replaced in place) keeps its own. No write reads inside a report.
`report_due_at` is the pass's order alone, so moving it never drops a
report. Only the
kinds that keep a report (`report` in the schema's `CONNECTION_KINDS`) are
written; a check of another kind's is answered and not kept."""

from __future__ import annotations

import builtins
import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, NamedTuple

from django.conf import settings
from django.db import DatabaseError, models
from django.utils import timezone
from pydantic import ValidationError

from common.locks import connection_check_lock, connection_checks_held
from openmagpie_schema.connection_checks import ConnectionCheckResponse
from openmagpie_schema.connection_kinds import keeps_report, kind_limit, report_class, settings_class
from openmagpie_schema.connection_reports import ConnectionReport
from openmagpie_schema.connections import ConnectionKind

from ...models import Connection
from ...operations.check import ConnectionCheckOperation
from .._errors import ConnectionGone, ConnectionNeeded
from ._model_lists import LLMModelLists
from ._reads import REPORT_DUE_FIELD, REPORTED_FIELD, UsableConnection
from ._rules import DEFAULT_FIELD, NAME_FIELD

logger = logging.getLogger("integrations")

# The columns a write reads to place its report (the row, its kind's settings shape).
_ID, _KIND, _SETTINGS = "id", "kind", "settings"


def report_of(connection: Connection) -> ConnectionReport | None:
    """The report kept on a row, as its kind's model (None: not reported
    yet; one unreadable, from an older shape, reads as none and the next
    check writes it anew)."""
    if connection.reported is None:
        return None
    try:
        return report_class(ConnectionKind(connection.kind)).model_validate(connection.reported)
    except ValidationError:
        return None


def refreshed(at: datetime) -> datetime:
    """When a report made `at` is due again (the background pass's
    `CONNECTION_REPORT_REFRESH_SECONDS`)."""
    return at + timedelta(seconds=settings.CONNECTION_REPORT_REFRESH_SECONDS)


def report_fields(report: ConnectionReport) -> dict[str, Any]:
    """A report as its row's columns: it, and when the pass checks again."""
    return {REPORTED_FIELD: report.model_dump(mode="json"), REPORT_DUE_FIELD: refreshed(report.reported_at)}


class SaveCheck(NamedTuple):
    """A save's check: what it said (`result`), and when it started (`at`),
    the time its report is stamped with."""

    result: ConnectionCheckResponse
    at: datetime


def checked_fields(kind: ConnectionKind, check: SaveCheck, prior: ConnectionReport | None = None) -> dict[str, Any]:
    """A save's check as the columns its report write carries (a create's
    insert, `record_check` over the report it kept, `prior`); none for a
    kind that keeps no report."""
    if not keeps_report(kind):
        return {}
    return report_fields(report_class(kind).of_check(check.result, at=check.at, prior=prior))


def check_report(
    kind: ConnectionKind, usable: UsableConnection | ConnectionNeeded, prior: ConnectionReport | None = None
) -> ConnectionReport:
    """Ask a connection's service now: its check's answer as its kind's
    report (the shared one for a kind that keeps none) over the one kept
    (`prior`), or why it can't be used (unreachable with that reason;
    nothing is called)."""
    now = timezone.now()
    cls = report_class(kind) if keeps_report(kind) else ConnectionReport
    if isinstance(usable, ConnectionNeeded):
        field = usable.fields[0] if usable.fields else None
        result = ConnectionCheckResponse(ok=False, answered=False, error=str(usable), field=field)
    else:
        result = ConnectionCheckOperation(usable.settings).run()
    return cls.of_check(result, at=now, prior=prior)


class ReportRead(NamedTuple):
    """A connection, its kept report (None: not reported yet) and whether a
    check is running now; from Check now, why the connection can't be used
    (`needed`, its report unreachable with those words)."""

    connection: Connection
    report: ConnectionReport | None
    checking: bool
    needed: ConnectionNeeded | None = None


class ConnectionReports:
    """One account's connections' reports: read off the rows it has, and
    written as its checks and runs learn them."""

    def __init__(
        self,
        rows: Callable[[ConnectionKind], models.QuerySet[Connection]],
        usable_of: Callable[[Connection], UsableConnection],
    ) -> None:
        self._rows = rows
        self._usable_of = usable_of

    def of_kind(self, kind: ConnectionKind) -> builtins.list[ReportRead]:
        """The account's connections of `kind`, up to the kind's limit (a
        kind that keeps a report has one; two creates at once can pass it,
        and a row past it is left out), the default first (for a kind that
        keeps one), then by name, each with its kept report."""
        limit = kind_limit(kind)
        if not keeps_report(kind) or limit is None:
            raise ValueError(f"{kind} connections keep no report to read, or have no limit to read them by")
        connections = builtins.list(self._rows(kind).order_by(f"-{DEFAULT_FIELD}", NAME_FIELD, "id")[:limit])
        running = connection_checks_held([str(connection.id) for connection in connections])
        return [ReportRead(c, report_of(c), str(c.id) in running) for c in connections]

    def llm_model_lists(self) -> LLMModelLists:
        """What each LLM connection last listed, read once off its row (no
        check's state): for a step save's model choice."""
        limit = kind_limit(ConnectionKind.LLM)
        connections = self._rows(ConnectionKind.LLM).order_by("id")[:limit]
        return LLMModelLists([(connection, report_of(connection)) for connection in connections])

    def record_check(self, connection: Connection, check: SaveCheck) -> None:
        """What an edit's check said, kept right after the edit's own write
        and apart from it (so a key-only edit still replaces its secret in
        place), only if no other write came between: `connection` is the row
        as the edit left it, its `updated_at` the edit's. Not kept, the edit
        still stands: the connection is made due, for the pass to report it."""
        kind = ConnectionKind(connection.kind)
        if not (fields := checked_fields(kind, check, prior=report_of(connection))):
            return
        row = self._rows(kind).filter(id=connection.id)
        try:
            if row.filter(updated_at=connection.updated_at).update(**fields):
                return
            # Another write came between: what it left is checked on the next pass.
        except DatabaseError:
            # A record, never a decision: the edit saved, so it isn't failed for want of it.
            logger.warning("connection report not kept for connection=%s", connection.id, exc_info=True)
        try:
            row.update(**{REPORT_DUE_FIELD: timezone.now()})
        except DatabaseError:
            logger.warning("connection not made due for connection=%s", connection.id, exc_info=True)

    def mark(
        self,
        connection_id: str,
        kind: ConnectionKind,
        *,
        version: datetime,
        available: bool,
        reason: str | None = None,
    ) -> None:
        """What a run learned: its connection's service can't be reached
        (`reason`), or answered again. Written only when that changes what's
        kept, so a run that agrees costs one read. Only a check makes a
        report (it alone knows what the service lists), so with none kept a
        run writes nothing; what it lists, any problem and `reported_at` stay
        as the last check found them, so the background pass still checks on
        time, and an answer over one that couldn't be reached makes it due
        now, for the pass to list what it serves again. A run's reason is
        about the connection's address. Kept only while the
        row is the version the run's engine was built from (`version`) and
        no report was written since the run read it (its `report_due_at`
        unmoved), so neither an edit nor a check made meanwhile is
        overwritten."""
        try:
            rows = self._rows(kind).filter(id=connection_id, updated_at=version)
            row = rows.only(_ID, _KIND, _SETTINGS, REPORTED_FIELD, REPORT_DUE_FIELD).first()
            kept = report_of(row) if row is not None else None
            if row is None or kept is None or kept.available == available:
                return
            address = settings_class(kind, row.settings).ADDRESS_FIELD
            changed = kept.marked(available=available, reason=reason, field=address)
            fields: dict[str, Any] = {REPORTED_FIELD: changed.model_dump(mode="json")}
            if available:
                fields[REPORT_DUE_FIELD] = timezone.now()
            # Every write of the report moves its turn, so an unmoved turn means
            # no check wrote since this read: the mark never overwrites one.
            rows.filter(**{REPORT_DUE_FIELD: row.report_due_at}).update(**fields)
        except DatabaseError:
            # A record, never a decision: a run doesn't fail for want of it.
            logger.warning("connection report not kept for connection=%s", connection_id, exc_info=True)

    def due_now(self, kind: ConnectionKind, connection_id: str) -> None:
        """What a run learned that only a check can report (the service no
        longer takes the saved key): the connection is made due, for the
        background pass to check it next. A record, never a decision."""
        try:
            self._rows(kind).filter(id=connection_id).update(**{REPORT_DUE_FIELD: timezone.now()})
        except DatabaseError:
            logger.warning("connection not made due for connection=%s", connection_id, exc_info=True)

    def postpone(self, connection: Connection) -> None:
        """A check that failed: the connection waits a refresh for its next
        turn, keeping what's kept; not after an edit made meanwhile (its own
        check set its turn)."""
        try:
            rows = self._rows(ConnectionKind(connection.kind))
            rows = rows.filter(id=connection.id, updated_at=connection.updated_at)
            rows.update(**{REPORT_DUE_FIELD: refreshed(timezone.now())})
        except DatabaseError:
            logger.warning("connection check not postponed for connection=%s", connection.id, exc_info=True)

    def check_now(self, connection: Connection, *, due_only: bool = False) -> ReportRead:
        """Ask the connection's service now and keep what it says; when a
        check of it is already running, what's kept, marked checking. The
        row is read again under the lock, so what's checked is what it holds
        now, and the answer is kept only if the row is still that version
        when the check ends (an edit meanwhile wrote its own). With
        `due_only` (the background pass), a row whose turn moved on since it
        was picked (checked meanwhile) is left as kept, calling nothing. A
        kind that keeps no report is asked and its answer not kept. Raises
        `ConnectionGone` when the row was deleted."""
        kind = ConnectionKind(connection.kind)
        rows = self._rows(kind).filter(id=connection.id)
        with connection_check_lock(str(connection.id)) as lease:
            row = rows.first()
            if row is None:
                raise ConnectionGone(f"no connection {connection.id} in this account")
            if not lease:
                return ReportRead(row, report_of(row), True)
            if due_only and row.report_due_at > timezone.now():
                return ReportRead(row, report_of(row), False)
            try:
                usable: UsableConnection | ConnectionNeeded = self._usable_of(row)
            except ConnectionNeeded as exc:
                usable = exc
            report = check_report(kind, usable, prior=report_of(row))
            if keeps_report(kind):
                # Of two checks that overlap (a lock that lapsed mid-check), the
                # last to finish is kept: both are of this version, seconds apart.
                rows.filter(updated_at=row.updated_at).update(**report_fields(report))
        return ReportRead(row, report, False, usable if isinstance(usable, ConnectionNeeded) else None)
