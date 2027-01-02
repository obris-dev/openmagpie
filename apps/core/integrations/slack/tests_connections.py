"""`/v1/connections` for Slack: checked with Slack before it's saved, named
for its workspace when given no name (a second one numbered), its bot token
masked; its channel and user lists (`<id>/slack-channels`,
`<id>/slack-users`); and its delete."""

from typing import Any
from unittest import mock

import httpx
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.testing import SLACK_CHECK_OK as ACME
from integrations.testing import llm_body, slack_body, with_check
from openmagpie_schema.connection_checks import ConnectionCheckResponse, LLMCheckResponse

CLIENT = "integrations.slack.services.client"


SCOPES = {"x-oauth-scopes": "chat:write,channels:read,groups:read,users:read"}


def workspace(name: str, team_id: str) -> dict[str, Any]:
    return {"ok": True, "team": name, "team_id": team_id, "user": "openmagpie"}


class SlackConnectionTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="slack@example.com", password="Str0ng-Passw0rd!").run()
        account_id = AccountService.Global.primary_account_id_for(user_id=str(self.user.id))
        assert account_id is not None
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _create(self, body: dict[str, Any], answer: ConnectionCheckResponse = ACME) -> dict[str, Any]:
        with with_check(answer):
            resp = self.client.post("/v1/connections", body, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()

    def _list(self, connection_id: str, *answers: httpx.Response | Exception, listing: str = "slack-channels"):
        with (
            mock.patch(f"{CLIENT}.outbound_block_reason", return_value=None),
            mock.patch(f"{CLIENT}.guarded_request", side_effect=list(answers)),
        ):
            return self.client.get(f"/v1/connections/{connection_id}/{listing}")

    def test_it_is_named_for_its_workspace_and_its_token_is_masked(self) -> None:
        first = self._create(slack_body())
        second = self._create(slack_body())
        named = self._create(slack_body(name="Client"))
        self.assertEqual([first["name"], second["name"], named["name"]], ["Acme", "Acme 2", "Client"])
        self.assertEqual(first["settings"], {"api_url": "https://slack.com/api", "bot_token": "***"})
        self.assertFalse(first["is_default"])

    def _with_slack(self, *answers: dict[str, Any]):
        replies = [httpx.Response(200, json=answer, headers=SCOPES) for answer in answers]
        return (
            mock.patch(f"{CLIENT}.outbound_block_reason", return_value=None),
            mock.patch(f"{CLIENT}.guarded_request", side_effect=replies),
        )

    def _save(self, method: str, url: str, body: dict[str, Any], answer: dict[str, Any]):
        blocked, call = self._with_slack(answer)
        with blocked, call:
            return getattr(self.client, method)(url, body, format="json")

    def test_an_edit_refuses_a_token_for_another_workspace(self) -> None:
        created = self._save("post", "/v1/connections", slack_body(), workspace("Acme", "T1")).json()
        url = f"/v1/connections/{created['id']}"
        resp = self._save("put", url, slack_body("xoxb-globex-token"), workspace("Globex", "T2"))
        self.assertEqual(resp.status_code, 400, resp.content)
        words = "This bot token is for another workspace (Globex). Add it as a new Slack connection."
        self.assertEqual(resp.json(), {"bot_token": [words]})
        # A new token for the same workspace (a reinstalled app) saves.
        resp = self._save("put", url, slack_body("xoxb-new-token"), workspace("Acme", "T1"))
        self.assertEqual(resp.status_code, 200, resp.content)

    def test_checking_a_token_for_another_workspace_says_so_under_it(self) -> None:
        created = self._save("post", "/v1/connections", slack_body(), workspace("Acme", "T1")).json()
        body = {**slack_body("xoxb-globex-token"), "connection_id": created["id"]}
        checked = self._save("post", "/v1/connections/check", body, workspace("Globex", "T2")).json()
        # FAILS (the drawer says Works, then the save is refused) if only a save holds the edit to its workspace.
        self.assertEqual((checked["ok"], checked["field"], checked["workspace"]), (False, "bot_token", "Globex"))

    def test_a_check_slack_refuses_isnt_saved_and_says_why_under_its_setting(self) -> None:
        no = ConnectionCheckResponse(ok=False, answered=True, error="Slack didn't accept it.", field="bot_token")
        with with_check(no):
            resp = self.client.post("/v1/connections", slack_body(), format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json(), {"bot_token": ["Slack didn't accept it."]})

    def test_its_channels_are_listed_by_name(self) -> None:
        created = self._create(slack_body())
        channels = [{"id": "C2", "name": "sales", "is_member": False}, {"id": "C1", "name": "alerts"}]
        resp = self._list(created["id"], httpx.Response(200, json={"ok": True, "channels": channels}))
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual([item["name"] for item in resp.json()["items"]], ["alerts", "sales"])
        self.assertTrue(resp.json()["complete"])

    def test_its_users_are_listed_by_name_without_bots_or_deactivated_ones(self) -> None:
        created = self._create(slack_body())
        members = [
            {"id": "U2", "name": "grace", "profile": {"real_name": "Grace Hopper"}},
            {"id": "U1", "name": "ada", "profile": {"display_name": "Ada", "real_name": "Ada Lovelace"}},
            {"id": "U3", "name": "gone", "deleted": True},
            {"id": "B1", "name": "a-bot", "is_bot": True},
            {"id": "USLACKBOT", "name": "slackbot"},
        ]
        resp = self._list(
            created["id"], httpx.Response(200, json={"ok": True, "members": members}), listing="slack-users"
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(
            [(item["id"], item["name"], item["real_name"], item["handle"]) for item in resp.json()["items"]],
            [("U1", "Ada", "Ada Lovelace", "ada"), ("U2", "Grace Hopper", "Grace Hopper", "grace")],
        )
        self.assertTrue(resp.json()["complete"])
        # A token Slack stopped taking, and Slack not answering, read as the channel list's do.
        revoked = httpx.Response(200, json={"ok": False, "error": "token_revoked"})
        refused = self._list(created["id"], revoked, listing="slack-users")
        self.assertEqual((refused.status_code, refused.json()["error"]), (409, "connection_reconnect"))
        self.assertIn("list its users", refused.json()["detail"])
        down = self._list(created["id"], httpx.ConnectError("down"), listing="slack-users")
        self.assertEqual(down.status_code, 502)

    def test_a_token_slack_stopped_taking_asks_for_it_again(self) -> None:
        created = self._create(slack_body())
        for answer, words in (
            ({"ok": False, "error": "token_revoked"}, "Slack didn't accept the saved bot token"),
            ({"ok": False, "error": "missing_scope", "needed": "channels:read"}, "doesn't have channels:read."),
            # Slack naming no scope still says a sentence.
            ({"ok": False, "error": "missing_scope"}, "doesn't have a scope it needs."),
        ):
            with self.subTest(answer=answer):
                resp = self._list(created["id"], httpx.Response(200, json=answer))
                self.assertEqual(resp.status_code, 409, resp.content)
                body = resp.json()
                self.assertEqual(
                    (body["error"], body["kind"], body["fields"]), ("connection_reconnect", "slack", ["bot_token"])
                )
                self.assertIn(words, body["detail"])

    def test_slack_asking_to_slow_down_is_a_503_with_when_to_try_again(self) -> None:
        created = self._create(slack_body())
        resp = self._list(created["id"], httpx.Response(429, headers={"retry-after": "30"}))
        self.assertEqual((resp.status_code, resp.headers.get("Retry-After")), (503, "30"))
        self.assertIn("slow down", resp.json()["detail"])

    def test_slack_not_answering_is_a_502_saying_so(self) -> None:
        created = self._create(slack_body())
        resp = self._list(created["id"], httpx.ConnectError("down"))
        self.assertEqual(resp.status_code, 502)
        self.assertIn("Can't reach Slack's API", resp.json()["detail"])

    def test_a_connection_that_isnt_slacks_has_no_channels(self) -> None:
        with with_check(LLMCheckResponse(ok=True, models=["m1"])):
            llm = self.client.post("/v1/connections", llm_body(), format="json").json()
        self.assertEqual(self._list(llm["id"]).status_code, 404)
        self.assertEqual(self._list(llm["id"], listing="slack-users").status_code, 404)

    def test_it_is_deleted(self) -> None:
        created = self._create(slack_body())
        self.assertEqual(self.client.delete(f"/v1/connections/{created['id']}").status_code, 204)
        self.assertEqual(self.client.get(f"/v1/connections/{created['id']}").status_code, 404)
