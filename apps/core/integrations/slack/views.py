"""Slack's views. `GET /v1/slack/app`: the link that makes the Slack app
with OpenMagpie's manifest filled in, and the bot's name, for Settings'
New connection. `GET /v1/connections/<id>/slack-channels` and
`/slack-users`: the channels a Slack connection's bot can see and the
workspace's users, for a Slack step's pickers (`.operations.listing`).
Each calls Slack, so each is throttled per user, on its own
(`slack_channels`, `slack_users`), so a picker opened again doesn't hold up
a connection's save."""

from __future__ import annotations

from typing import Any, ClassVar

from rest_framework import status
from rest_framework.response import Response

from accounts.api import AccountScopedAPIView
from openmagpie_schema.connections import ConnectionKind
from openmagpie_schema.slack import SlackAppResponse

from ..api import CallsOutThrottled, ConnectionNotFound, ConnectionScopedAPIView, connection_needed
from ..services import ConnectionNeeded
from .manifest import bot_name, create_app_url
from .operations.listing import SlackChannelsOperation, SlackUnavailable, SlackUsersOperation, _SlackListOperation


class SlackAppView(AccountScopedAPIView):
    """Slack's Create New App page with OpenMagpie's manifest filled in
    (`SlackAppResponse`); it reads no connection and calls nothing."""

    def get(self, request):
        return Response(SlackAppResponse(create_url=create_app_url(), bot_name=bot_name()).model_dump(mode="json"))


class _SlackListView(CallsOutThrottled, ConnectionScopedAPIView):
    """One of a Slack connection's lists (`operation`'s). 404 for a
    connection that isn't Slack's; a saved token Slack won't take, or one
    without a scope, is the coded 409 (enter it again); Slack asking to slow
    down is a 503 (with `Retry-After` when it said), not answering a 502,
    each saying so."""

    throttle_scope: ClassVar[str]
    operation: ClassVar[type[_SlackListOperation[Any]]]
    calls_out = ("GET",)

    def get(self, request, connection_id: str):
        if self.connection.kind != ConnectionKind.SLACK:
            raise ConnectionNotFound(connection_id)
        try:
            settings = self.connection_svc.usable_of(self.connection).settings
            listed = self.operation(connection_id, settings).run()
        except ConnectionNeeded as exc:
            return connection_needed(exc)
        except SlackUnavailable as exc:
            return _unavailable(exc)
        return Response(listed.model_dump(mode="json"))


class SlackChannelsView(_SlackListView):
    """The workspace's channels the bot can see, by name (`SlackChannelListResponse`)."""

    throttle_scope = "slack_channels"
    operation = SlackChannelsOperation


class SlackUsersView(_SlackListView):
    """The workspace's users, by name (`SlackUserListResponse`)."""

    throttle_scope = "slack_users"
    operation = SlackUsersOperation


def _unavailable(exc: SlackUnavailable) -> Response:
    if not exc.rate_limited:
        return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
    headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after is not None else None
    return Response({"detail": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE, headers=headers)
