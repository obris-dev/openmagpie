"""`GET /v1/engines`: the account's LLM connections, the default first, each
with its status, and which one a step that names none runs on."""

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

    def _add(self, name: str, url: str) -> str:
        llm = OpenAICompatSettings(base_url=url, default_model="m1")
        return str(self.svc.seed(user_id=self.user_id, name=name, settings=llm).id)

    def test_lists_each_connection_the_default_first(self) -> None:
        home = self._add("Home", "http://home.test/v1")
        work = self._add("Away", "http://away.test/v1")
        status = EngineStatus(kind="openai_compat", default_model="m1", available=True, available_models=["m1"])
        # The status call would reach the upstream; the answer is canned.
        with mock.patch(f"{ENGINE}.status", return_value=status):
            resp = self.client.get("/v1/engines")
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        self.assertEqual((body["default_connection_id"], body["default_kind"]), (home, "openai_compat"))
        self.assertEqual(
            [(item["connection_id"], item["name"]) for item in body["items"]], [(home, "Home"), (work, "Away")]
        )

    def test_none_is_an_empty_list(self) -> None:
        resp = self.client.get("/v1/engines")
        self.assertEqual(resp.json(), {"items": [], "default_kind": "", "default_connection_id": ""})
