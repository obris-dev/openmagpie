"""`/v1/connections` for an LLM connection (`openai_compat`): checked with
the LLM before it's saved, one per account (a second refused, as for any
kind), and a key left empty reads back empty, one that's set masked."""

from typing import Any

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.services import ConnectionService
from integrations.tests_connections import with_check
from openmagpie_schema.connections import ConnectionCheckResponse

OK = ConnectionCheckResponse(ok=True, models=["m1", "m2"])


def _llm(url: str = "http://ollama.test:11434/v1", key: str = "") -> dict[str, Any]:
    return {"kind": "openai_compat", "settings": {"base_url": url, "api_key": key, "default_model": "m1"}}


class LLMConnectionTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="llm@example.com", password="Str0ng-Passw0rd!").run()
        account_id = AccountService.Global.primary_account_id_for(user_id=str(self.user.id))
        assert account_id is not None
        self.account_id: str = account_id
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _create(self, body: dict[str, Any], status: int = 201) -> dict[str, Any]:
        with with_check(OK) as check:
            resp = self.client.post("/v1/connections", body, format="json")
        self.assertEqual(resp.status_code, status, resp.content)
        if status == 201:
            check.assert_called_once()
        return resp.json()

    def test_one_per_account(self) -> None:
        self._create(_llm())
        refused = self._create(_llm(url="http://laptop.test:1234/v1"), status=400)
        self.assertIn("already connected", refused["kind"][0])

    def test_a_key_left_empty_reads_empty_and_one_set_is_masked(self) -> None:
        local = self._create(_llm())
        self.assertEqual(local["settings"]["api_key"], "")
        body = {**_llm(url="https://api.openai.test/v1", key="sk-test")}
        with with_check(OK):
            resp = self.client.put(f"/v1/connections/{local['id']}", body, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["settings"]["api_key"], "***")
        llm = ConnectionService(account_id=self.account_id).usable_llm().settings
        self.assertEqual(getattr(llm, "api_key", None), "sk-test")
