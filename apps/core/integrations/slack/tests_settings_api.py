"""What Settings | Slack reads: the link that makes the Slack app with the
manifest filled in (`/v1/slack/app`), and each connection's status as last
checked, with its workspace (`statuses?kind=slack`)."""

import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import yaml
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.models import Connection
from integrations.slack.manifest import bot_name
from integrations.testing import SLACK_CHECK_OK, llm_body, slack_body, with_check
from openmagpie_schema.connection_checks import ConnectionCheckResponse, LLMCheckResponse


def _signed_in(email: str) -> APIClient:
    user = SignupOperation(email=email, password="Str0ng-Passw0rd!").run()
    assert AccountService.Global.primary_account_id_for(user_id=str(user.id)) is not None
    client = APIClient()
    client.force_authenticate(user=user)
    return client


class SlackAppLinkTests(TestCase):
    def test_the_link_opens_slacks_create_page_with_the_manifest_filled_in(self) -> None:
        resp = _signed_in("app@example.com").get("/v1/slack/app")
        self.assertEqual(resp.status_code, 200, resp.content)
        url = urlsplit(resp.json()["create_url"])
        self.assertEqual((url.scheme, url.netloc, url.path), ("https", "api.slack.com", "/apps"))
        query = parse_qs(url.query)
        self.assertEqual(query["new_app"], ["1"])
        # FAILS if the link carries anything but the manifest as it's kept.
        manifest = yaml.safe_load((Path(__file__).parent / "manifest.yaml").read_text())
        self.assertEqual(json.loads(query["manifest_json"][0]), manifest)

    def test_it_names_the_bot_to_invite_as_the_manifest_does(self) -> None:
        resp = _signed_in("bot@example.com").get("/v1/slack/app")
        self.assertEqual((resp.json()["bot_name"], bot_name()), ("OpenMagpie", "OpenMagpie"))

    def test_it_needs_a_signed_in_person(self) -> None:
        self.assertIn(APIClient().get("/v1/slack/app").status_code, (401, 403))


class ConnectionStatusesTests(TestCase):
    def setUp(self) -> None:
        self.client = _signed_in("statuses@example.com")

    def _create(
        self, body: dict[str, Any], answer: ConnectionCheckResponse = SLACK_CHECK_OK, client: APIClient | None = None
    ) -> dict[str, Any]:
        with with_check(answer):
            resp = (client or self.client).post("/v1/connections", body, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()

    def _statuses(self, kind: str | None = "slack"):
        return self.client.get("/v1/connections/statuses", {"kind": kind} if kind else {})

    def test_each_slack_connection_is_listed_by_name_with_its_workspace_as_last_checked(self) -> None:
        zeta = self._create(slack_body(name="Zeta"))
        quiet = self._create(slack_body(name="Quiet"))
        Connection.objects.filter(id=quiet["id"]).update(reported=None)
        resp = self._statuses()
        self.assertEqual(resp.status_code, 200, resp.content)
        items = resp.json()["items"]
        # By name: Quiet before Zeta, though Zeta was made first.
        self.assertEqual([item["connection_id"] for item in items], [quiet["id"], zeta["id"]])
        checked = items[1]
        self.assertEqual((checked["available"], checked["service_name"]), (True, "Acme"))
        self.assertIsNotNone(checked["checked_at"])
        # Never checked: not available, with nothing to say yet.
        self.assertEqual((items[0]["checked_at"], items[0]["service_name"]), (None, None))

    def test_llm_connections_list_the_default_first(self) -> None:
        first = self._create(llm_body(name="b-first"), LLMCheckResponse(ok=True, models=["m1"]))
        second = self._create(
            {**llm_body(name="a-second"), "is_default": True}, LLMCheckResponse(ok=True, models=["m1"])
        )
        items = self._statuses("llm").json()["items"]
        self.assertEqual([item["connection_id"] for item in items], [second["id"], first["id"]])
        self.assertEqual(items[0]["available_models"], ["m1"])

    def test_another_accounts_connections_are_not_listed(self) -> None:
        mine = self._create(slack_body(name="Mine"))
        self._create(slack_body(name="Theirs"), client=_signed_in("other@example.com"))
        # FAILS if the list isn't scoped to the account: Theirs would be listed too.
        self.assertEqual([item["connection_id"] for item in self._statuses().json()["items"]], [mine["id"]])

    def test_a_kind_that_keeps_no_status_or_no_kind_is_refused_naming_the_kinds_that_do(self) -> None:
        for kind, says in (
            (None, "pick a kind: llm, slack"),
            ("openbower", "no status is kept for openbower connections; pick one of: llm, slack"),
            ("nope", "no status is kept for nope connections; pick one of: llm, slack"),
        ):
            with self.subTest(kind=kind):
                resp = self._statuses(kind)
                self.assertEqual((resp.status_code, resp.json()), (400, {"kind": [says]}))
