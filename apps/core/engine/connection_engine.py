"""`ConnectionEngine`: an engine bound to the LLM connection it runs on, so
each call says what it learned of that connection's server
(`ConnectionReports.mark`): a call that answered, that it's available; one
that couldn't reach it, that it isn't and why. A call that failed any other
way (a refused key, a bad request) says nothing, and every error still goes
on to its caller (the drain retries or records it). What it learned is kept
only while the connection is still the version the engine was built from, so
a run on settings edited meanwhile never marks the edited connection."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from functools import cached_property

from integrations.services import ConnectionReports, ConnectionService
from openmagpie_schema.connections import ConnectionKind
from openmagpie_schema.watch_actions import ExtractField
from sources.payloads import SourcePayload

from .engines import Engine, ExtractionResult, JudgmentResult


class ConnectionEngine:
    """`engine` as the account's connection `connection_id` runs it, built
    from the connection as it was at `version` (its `updated_at`)."""

    def __init__(self, engine: Engine, *, account_id: str, connection_id: str, version: datetime) -> None:
        self.engine = engine
        self.kind = engine.kind
        self.call_errors = engine.call_errors
        self.connection_id = connection_id
        self.version = version
        self.account_id = account_id

    @cached_property
    def _reports(self) -> ConnectionReports:
        return ConnectionService(account_id=self.account_id).reports

    def judge(
        self,
        payload: SourcePayload,
        *,
        instructions: str,
        model: str | None = None,
        external_content: str | None = None,
    ) -> JudgmentResult:
        return self._reporting(
            lambda: self.engine.judge(
                payload, instructions=instructions, model=model, external_content=external_content
            )
        )

    def extract(
        self,
        payload: SourcePayload,
        *,
        fields: list[ExtractField],
        instructions: str = "",
        model: str | None = None,
        external_content: str | None = None,
    ) -> ExtractionResult:
        return self._reporting(
            lambda: self.engine.extract(
                payload, fields=fields, instructions=instructions, model=model, external_content=external_content
            )
        )

    def unreachable_reason(self, exc: BaseException) -> str | None:
        return self.engine.unreachable_reason(exc)

    def _reporting[T](self, call: Callable[[], T]) -> T:
        try:
            result = call()
        except self.call_errors as exc:
            if reason := self.engine.unreachable_reason(exc):
                self._mark(available=False, reason=reason)
            raise
        self._mark(available=True)
        return result

    def _mark(self, *, available: bool, reason: str | None = None) -> None:
        self._reports.mark(
            self.connection_id, ConnectionKind.LLM, version=self.version, available=available, reason=reason
        )
