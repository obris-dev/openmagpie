"""`GET /v1/engines`: the account's LLM connection with its status, and
the one a step runs on; none when the account has none."""

from unittest import mock

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.services import ConnectionService
from openmagpie_schema.connections import OpenAICompatSettings
from openmagpie_schema.engine import EngineStatus

ENGINE = "engine.engines.openai_compat.engine.OpenAICompatEngine"


class EngineListViewTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="engines@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        self.user_id = str(user.id)
        account_id = AccountService.Global.primary_account_id_for(user_id=self.user_id)
        assert account_id is not None
        self.svc = ConnectionService(account_id=account_id)

    def test_lists_the_accounts_connection(self) -> None:
        llm = OpenAICompatSettings(base_url="http://home.test/v1", default_model="m1")
        home = str(self.svc.seed(user_id=self.user_id, settings=llm).id)
        status = EngineStatus(kind="openai_compat", default_model="m1", available=True, available_models=["m1"])
        # The status call would reach the upstream; the answer is canned.
        with mock.patch(f"{ENGINE}.status", return_value=status):
            resp = self.client.get("/v1/engines")
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        self.assertEqual((body["default_connection_id"], body["default_kind"]), (home, "openai_compat"))
        self.assertEqual([item["connection_id"] for item in body["items"]], [home])

    def test_none_is_an_empty_list(self) -> None:
        resp = self.client.get("/v1/engines")
        self.assertEqual(resp.json(), {"items": [], "default_kind": "", "default_connection_id": ""})
