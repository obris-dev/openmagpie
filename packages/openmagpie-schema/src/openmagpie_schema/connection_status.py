"""A connection's status as every client is shown it
(`ConnectionStatusResponse`): Check now's answer, each of
`/v1/connections/statuses`'s items (`ConnectionStatusItem`) and of
`/v1/engines`'s (`engine.EngineStatus`), built from what its service last
reported (`connection_reports`)."""

from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, Field

from .connection_reports import ConnectionReport


class ConnectionStatusResponse(BaseModel):
    """A connection's status as a client shows it (`of`): `POST
    /v1/connections/<id>/check` (Check now) answers it, the status as its
    service says it now, or the one kept while a check of it is already
    running (`checking`); `/v1/connections/statuses` lists it per
    connection of a kind, and `/v1/engines` per LLM connection.

    Not checked yet: `checked_at` None, so `available` is False with no
    reason. Available: the service answered, which isn't the same as
    usable: `problem` is it answering but refusing the connection's
    settings (a key it doesn't take, no API at the address, a default model
    it doesn't serve, an answer too big or too slow), and `available_models`
    are the ones it serves (empty when it listed none). Not available: it
    couldn't be reached (or a server error stood in for it);
    `unreachable_reason` says why and names the address the server tried,
    `available_models` is empty. `field` is the setting a reason or problem is about. A connection
    that can't be used answers Check now with the coded 409 instead
    (`ConnectionNeededResponse`), its report kept as unreachable."""

    available: bool
    available_models: list[str] = Field(default_factory=list)
    unreachable_reason: str | None = None
    problem: str | None = None
    field: str | None = None
    checked_at: AwareDatetime | None = None
    checking: bool = False
    # What the service calls the account a check last reached (a Slack
    # workspace's name, kept by a check that didn't reach one); None for a
    # kind whose service has one, or before any check reached it.
    service_name: str | None = None

    @classmethod
    def of(cls, report: ConnectionReport | None, *, checking: bool) -> ConnectionStatusResponse:
        """A kept report (None: not checked yet) as it's shown: what its
        service lists (an LLM's models) are its `available_models`, and
        `field` is the setting of what's shown (the problem's while it
        answers, the reason's while it can't be reached)."""
        if report is None:
            return ConnectionStatusResponse(available=False, checking=checking)
        up = report.available
        return ConnectionStatusResponse(
            available=up,
            available_models=report.listed() if up else [],
            unreachable_reason=None if up else report.unreachable_reason,
            problem=report.problem if up else None,
            # A report's `field` is set only with its problem (`of_check`).
            field=report.field if up else report.unreachable_field,
            checked_at=report.reported_at,
            checking=checking,
            service_name=report.service_name(),
        )


class ConnectionStatusItem(ConnectionStatusResponse):
    """One of the account's connections of a kind and its status, as
    `GET /v1/connections/statuses?kind=` lists it."""

    connection_id: str

    @classmethod
    def of_connection(
        cls, report: ConnectionReport | None, *, checking: bool, connection_id: str
    ) -> ConnectionStatusItem:
        """A connection's kept report as the list shows it (`of`), with its id."""
        shown = ConnectionStatusResponse.of(report, checking=checking)
        return cls(**shown.model_dump(), connection_id=connection_id)


class ConnectionStatusListResponse(BaseModel):
    """`GET /v1/connections/statuses?kind=`: each of the account's
    connections of a kind that keeps a report, up to the kind's limit, the
    default first (for a kind that keeps one), then by name, with its
    status as last checked, calling no service. Settings' lists read it;
    `/v1/engines` is the Model picker's and the CLI's."""

    items: list[ConnectionStatusItem] = Field(default_factory=list)
