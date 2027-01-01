"""The Slack check: one `auth.test`, Slack's answer said in words under its
setting (a refusal comes as a 200 with `ok: false`), the scopes a step needs
read off its answer, and the workspace's name when it works."""

from pathlib import Path
from unittest import mock

import httpx
import yaml
from django.test import SimpleTestCase

from common.safe_http import SsrfBlocked
from integrations.slack.operations.check import SlackCheckOperation
from integrations.slack.services.client import NEEDED_SCOPES
from integrations.slack.words import RATE_LIMITED, TOKEN_REFUSED, TOKEN_REVOKED_WORDS, UNAVAILABLE
from openmagpie_schema.connection_checks import SlackCheckResponse
from openmagpie_schema.slack import SLACK_API_URL, SlackSettings

TOKEN = "xoxb-test-token"
SETTINGS = SlackSettings(bot_token=TOKEN)
SCOPES = {"x-oauth-scopes": "chat:write,channels:read,groups:read,users:read"}
WORKS = {"ok": True, "team": "Acme", "team_id": "T1", "user": "openmagpie"}


def refused(error: str, **extra: str) -> httpx.Response:
    return httpx.Response(200, json={"ok": False, "error": error, **extra})


class SlackCheckTests(SimpleTestCase):
    def _check(self, answer: httpx.Response | Exception) -> tuple[SlackCheckResponse, mock.MagicMock]:
        with (
            mock.patch("integrations.slack.services.client.outbound_block_reason", return_value=None),
            mock.patch("integrations.slack.services.client.guarded_request", side_effect=[answer]) as call,
        ):
            result = SlackCheckOperation(SETTINGS).run()
        if not isinstance(result, SlackCheckResponse):
            raise TypeError(f"a Slack check answered a {type(result).__name__}")
        return result, call

    def test_a_working_token_is_ok_with_its_workspace(self) -> None:
        result, call = self._check(httpx.Response(200, json=WORKS, headers=SCOPES))
        self.assertEqual((result.ok, result.workspace), (True, "Acme"))
        self.assertEqual(call.call_args.args, ("GET", f"{SLACK_API_URL}/auth.test"))
        self.assertEqual(call.call_args.kwargs["headers"], {"Authorization": f"Bearer {TOKEN}"})

    def test_a_token_without_a_scope_a_step_needs_is_refused_naming_it(self) -> None:
        result, _ = self._check(httpx.Response(200, json=WORKS, headers={"x-oauth-scopes": "chat:write"}))
        self.assertEqual((result.ok, result.answered, result.field), (False, True, "bot_token"))
        self.assertIn("doesn't have channels:read", result.error or "")
        # FAILS (its row shows no workspace) if a refusal drops the workspace it reached.
        self.assertEqual((result.workspace, result.workspace_id), ("Acme", "T1"))

    def test_a_token_without_groups_read_is_refused(self) -> None:
        # The channel list asks for the private channels the bot is in.
        result, _ = self._check(
            httpx.Response(200, json=WORKS, headers={"x-oauth-scopes": "chat:write,channels:read,users:read"})
        )
        self.assertEqual((result.ok, result.field), (False, "bot_token"))
        self.assertIn("doesn't have groups:read", result.error or "")

    def test_the_manifest_asks_for_exactly_the_scopes_the_check_needs(self) -> None:
        manifest = yaml.safe_load((Path(__file__).parent / "manifest.yaml").read_text())
        self.assertEqual(tuple(manifest["oauth_config"]["scopes"]["bot"]), NEEDED_SCOPES)
        # Its direct messages open, and read-only: it only sends.
        app_home = manifest["features"]["app_home"]
        self.assertEqual((app_home["messages_tab_enabled"], app_home["messages_tab_read_only_enabled"]), (True, True))

    def test_an_answer_that_doesnt_list_scopes_isnt_refused_for_them(self) -> None:
        self.assertTrue(self._check(httpx.Response(200, json=WORKS))[0].ok)

    def test_each_answer_is_said_under_its_setting(self) -> None:
        cases = [
            (refused("invalid_auth"), "bot_token", TOKEN_REFUSED),
            (refused("account_inactive"), "bot_token", TOKEN_REFUSED),
            (refused("token_revoked"), "bot_token", TOKEN_REVOKED_WORDS),
            (refused("missing_scope", needed="channels:read"), "bot_token", "doesn't have channels:read"),
            (refused("ratelimited"), "api_url", RATE_LIMITED),
            (httpx.Response(429, headers={"retry-after": "30"}), "api_url", RATE_LIMITED),
            # Slack's own outage, not the token.
            (refused("internal_error"), "api_url", UNAVAILABLE),
            (refused("service_unavailable"), "api_url", UNAVAILABLE),
            (refused("team_not_found"), "bot_token", "(team_not_found)"),
            # Something answered, but not Slack's API.
            (httpx.Response(200, text="<html>home</html>"), "api_url", "not as Slack's API"),
            (httpx.Response(200, json={"items": []}), "api_url", "not as Slack's API"),
            (httpx.Response(200, json={"ok": True, "team": 5}), "api_url", "not as Slack's API"),
            (httpx.Response(404), "api_url", "not as Slack's API"),
            (httpx.Response(301, headers={"location": "https://example.com/"}), "api_url", "not as Slack's API"),
            (httpx.Response(503), "api_url", "Can't reach Slack's API"),
            (httpx.ConnectError("refused"), "api_url", "Can't reach Slack's API"),
            (SsrfBlocked("10.0.0.1"), "api_url", "resolves to a blocked address"),
            (httpx.InvalidURL("bad host"), "api_url", "isn't an address this server can call"),
        ]
        for answer, field, words in cases:
            with self.subTest(answer=answer):
                result, _ = self._check(answer)
                self.assertEqual((result.ok, result.field), (False, field))
                self.assertIn(words, result.error or "")
                self.assertNotIn(TOKEN, result.error or "")

    def test_a_blocked_address_is_refused_before_any_call(self) -> None:
        with (
            mock.patch("integrations.slack.services.client.outbound_block_reason", return_value="it's private"),
            mock.patch("integrations.slack.services.client.guarded_request") as call,
        ):
            result = SlackCheckOperation(SETTINGS).run()
        call.assert_not_called()
        self.assertEqual((result.ok, result.answered, result.field), (False, False, "api_url"))
        self.assertIn("it's private", result.error or "")
