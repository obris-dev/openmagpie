"""Connections API resource client: `/v1/connections`. The request and
response models live once in the shared `openmagpie_schema.connections`."""

from __future__ import annotations

from typing import Any

from openmagpie_schema.connection_checks import ConnectionCheckResponse
from openmagpie_schema.connection_kinds import check_result_class
from openmagpie_schema.connection_status import ConnectionStatusResponse
from openmagpie_schema.connections import (
    ConnectionKind,
    ConnectionListResponse,
    ConnectionMutationResponse,
    ConnectionWire,
)
from openmagpie_schema.slack import SlackChannelListResponse, SlackUserListResponse

from .. import routes
from ..http import MagpieClient

__all__ = ["ConnectionApi", "ConnectionMutationResponse", "ConnectionWire"]


class ConnectionApi:
    """Resource client for `/v1/connections`."""

    def __init__(self, http: MagpieClient) -> None:
        self._http = http

    def list(
        self, *, after: str | None = None, limit: int | None = None, kind: ConnectionKind | None = None
    ) -> ConnectionListResponse:
        """One page, newest first; pass the previous page's `next_cursor` as
        `after` (opaque). `next_cursor` is None when no more rows exist."""
        params: dict[str, Any] = {}
        if after:
            params["after"] = after
        if limit is not None:
            params["limit"] = limit
        if kind is not None:
            params["kind"] = kind.value
        raw = self._http.get(routes.connections.collection, params=params or None)
        return ConnectionListResponse.model_validate(raw)

    def get(self, connection_id: str) -> ConnectionWire:
        return ConnectionWire.model_validate(self._http.get(routes.connections.detail(connection_id)))

    def create(self, body: dict[str, Any], *, dry_run: bool = False) -> ConnectionMutationResponse:
        params = {"dry_run": "true"} if dry_run else None
        raw = self._http.post(routes.connections.collection, json_body=body, params=params)
        return ConnectionMutationResponse.model_validate(raw)

    def update(self, connection_id: str, body: dict[str, Any], *, dry_run: bool = False) -> ConnectionMutationResponse:
        params = {"dry_run": "true"} if dry_run else None
        raw = self._http.put(routes.connections.detail(connection_id), json_body=body, params=params)
        return ConnectionMutationResponse.model_validate(raw)

    def delete(self, connection_id: str) -> None:
        self._http.delete(routes.connections.detail(connection_id))

    def check(self, body: dict[str, Any]) -> ConnectionCheckResponse:
        """What the service says of these settings, saving nothing
        (`connection_id` set: a masked secret is that connection's), read
        as its kind's check answers (the shared answer for a kind it doesn't know)."""
        answer = self._http.post(routes.connections.check, json_body=body)
        return check_result_class(str(body.get("kind", ""))).model_validate(answer)

    def slack_channels(self, connection_id: str) -> SlackChannelListResponse:
        """The channels a Slack connection's bot can see, by name (`complete`
        false when that's not all of them)."""
        return SlackChannelListResponse.model_validate(self._http.get(routes.connections.slack_channels(connection_id)))

    def slack_users(self, connection_id: str) -> SlackUserListResponse:
        """The users in a Slack connection's workspace (not bots or
        deactivated ones), by name (`complete` false when that's not all)."""
        return SlackUserListResponse.model_validate(self._http.get(routes.connections.slack_users(connection_id)))

    def check_now(self, connection_id: str) -> ConnectionStatusResponse:
        """Ask a saved connection's service now; the server keeps what it
        says (while a check of it is already running: the last one, with
        `checking`)."""
        raw = self._http.post(routes.connections.check_now(connection_id), json_body={})
        return ConnectionStatusResponse.model_validate(raw)
