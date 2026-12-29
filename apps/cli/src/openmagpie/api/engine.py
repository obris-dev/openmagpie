"""Engines API resource client: `/v1/engines`, what each of the account's
LLM connections last reported (`magpie llm list`). Response models live in
the shared `openmagpie_schema.engine` module and are imported verbatim."""

from __future__ import annotations

from openmagpie_schema.engine import EngineListResponse, EngineStatus

from .. import routes
from ..http import MagpieClient

__all__ = ["EngineApi", "EngineListResponse", "EngineStatus"]


class EngineApi:
    """Resource client for `/v1/engines`."""

    def __init__(self, http: MagpieClient) -> None:
        self._http = http

    def list(self) -> EngineListResponse:
        """GET /v1/engines: each LLM connection as last checked, the default
        first, and which one is the default (`default_connection_id`)."""
        return EngineListResponse.model_validate(self._http.get(routes.engines.collection))
