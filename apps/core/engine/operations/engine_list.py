"""`EngineListOperation(account_id=...)`: how an account's LLM connections
are doing, said the same way (`EngineStatus`): as last checked (`run`, what
`/v1/engines` lists, calling no LLM but once for a default never checked),
or its default asked now and kept (`check_default`, what
`manage.py engine_status` reports)."""

from __future__ import annotations

from functools import cached_property

from integrations.models import Connection
from integrations.services import ConnectionGone, ConnectionService, ReportRead
from openmagpie_schema.connection_status import ConnectionStatusResponse
from openmagpie_schema.connections import API_FIELD, ConnectionKind, OpenAICompatSettings
from openmagpie_schema.engine import EngineListResponse, EngineStatus


class EngineListOperation:
    """The account's LLM connections' statuses (what each one's service
    last reported, as shown), read through its
    connection service. Never raises for an LLM that can't be reached or a
    connection that can't be used: either is `available=False` with why."""

    def __init__(self, *, account_id: str) -> None:
        self.account_id = account_id

    @cached_property
    def svc(self) -> ConnectionService:
        return ConnectionService(account_id=self.account_id)

    def run(self) -> EngineListResponse:
        """Each LLM connection as last checked, the default first; one not
        checked yet is `available=False` with no `checked_at`. The default
        never checked, with no check running (a signup's), is checked now,
        once, so a first open shows real models; a stale one waits for the
        background pass."""
        reads = self.svc.reports.of_kind(ConnectionKind.LLM)
        if not reads:
            return EngineListResponse()
        first = reads[0]
        if first.connection.is_default and first.report is None and not first.checking:
            try:
                reads[0] = first = self.svc.reports.check_now(first.connection)
            except ConnectionGone:  # deleted since it was read: list what's left
                return self._listed(self.svc.reports.of_kind(ConnectionKind.LLM))
        return self._listed(reads)

    def _listed(self, reads: list[ReportRead]) -> EngineListResponse:
        if not reads:
            return EngineListResponse()
        first = reads[0]
        default = first.connection if first.connection.is_default else None
        return EngineListResponse(
            items=[engine_status_of(read) for read in reads],
            default_kind=engine_kind(default) if default is not None else "",
            default_connection_id=str(default.id) if default is not None else None,
        )

    def check_default(self) -> ReportRead | None:
        """The default LLM connection asked now, its answer kept; None when
        the account has none."""
        default = self.svc.default_of(ConnectionKind.LLM)
        if default is None:
            return None
        try:
            return self.svc.reports.check_now(default)
        except ConnectionGone:  # deleted since it was read
            return None


def engine_status_of(read: ReportRead) -> EngineStatus:
    """A connection's kept report as `/v1/engines` shows it."""
    connection = read.connection
    shown = ConnectionStatusResponse.of(read.report, checking=read.checking)
    return EngineStatus(
        kind=engine_kind(connection),
        connection_id=str(connection.id),
        name=connection.name,
        default_model=str(connection.settings.get(OpenAICompatSettings.MODEL_FIELD, "")),
        **shown.model_dump(),
    )


def engine_kind(connection: Connection) -> str:
    """The engine a connection runs on: the API it speaks."""
    return str(connection.settings.get(API_FIELD, ""))
