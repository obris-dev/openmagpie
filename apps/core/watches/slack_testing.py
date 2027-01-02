"""What the Slack step's tests share: an account with a Slack connection,
a step's body (to a channel; `recipient=to_user(...)` for a user), and a
watch made with steps. Slack doesn't answer a save's
name lookup unless a test says what it answers."""

from __future__ import annotations

from typing import Any
from unittest import mock

import httpx
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.testing import stored_slack_connection
from openmagpie_schema.slack import SLACK_API_URL

POST_URL = f"{SLACK_API_URL}/chat.postMessage"
NAME_CALL = "integrations.slack.services.client.guarded_request"


def info(channel_id: str, name: str) -> httpx.Response:
    return httpx.Response(200, json={"ok": True, "channel": {"id": channel_id, "name": name}})


def to_channel(channel_id: str, name: str = "") -> dict[str, str]:
    """A step's recipient: channel `channel_id`."""
    return {"kind": "channel", "id": channel_id, "name": name}


def to_user(user_id: str, name: str = "") -> dict[str, str]:
    """A step's recipient: user `user_id`."""
    return {"kind": "user", "id": user_id, "name": name}


def user_info(user_id: str, display_name: str) -> httpx.Response:
    return httpx.Response(
        200, json={"ok": True, "user": {"id": user_id, "name": "handle", "profile": {"display_name": display_name}}}
    )


class SlackStepTestCase(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="slack-step@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        self.user_id = str(user.id)
        self.account_id = str(AccountService.Global.primary_account_id_for(user_id=str(user.id)))
        self.connection = stored_slack_connection(self.account_id)
        self.connection_id = str(self.connection.id)
        allowed = mock.patch("integrations.slack.services.client.outbound_block_reason", return_value=None)
        allowed.start()
        self.addCleanup(allowed.stop)
        unnamed = mock.patch(NAME_CALL, side_effect=httpx.ConnectError("x"))
        unnamed.start()
        self.addCleanup(unnamed.stop)

    def _config(self, **config: Any) -> dict[str, Any]:
        fields = [{"label": "Points", "input": "score"}]
        return {"connection_id": self.connection_id, "recipient": to_channel("C0123ABCD"), "fields": fields, **config}

    def _step(self, **config: Any) -> dict[str, Any]:
        return {"kind": "slack", "config": self._config(**config)}

    def _watch(self, *steps: dict[str, Any]) -> Any:
        return self.client.post(
            "/v1/watches", {"name": "LLM launches", "feed_ids": [], "actions": list(steps)}, format="json"
        )

    def _named(self, *answers: httpx.Response | Exception) -> Any:
        """Slack answering a save's name lookups with `answers`, in turn."""
        return mock.patch(NAME_CALL, side_effect=list(answers))
