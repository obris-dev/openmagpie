"""`/v1/connections` for an LLM connection (`openai_compat`): checked with
the LLM before it's saved, one per account (a second refused, as for any
kind), a key left empty reads back empty and one that's set masked, and its
address follows LLM_BLOCK_PRIVATE_IPS rather than the webhook rules."""

from typing import Any
from unittest import mock

from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.models import Connection
from integrations.outbound import OUTBOUND_POLICIES
from integrations.services import ConnectionNeeded, ConnectionService
from integrations.tests_connections import with_check
from openmagpie_schema.connections import ConnectionCheckResponse, ConnectionKind, ConnectionProblem

OK = ConnectionCheckResponse(ok=True, models=["m1", "m2"])
LOCAL = "http://192.168.1.5:11434/v1"
WEBHOOKS_LOCKED = {"WEBHOOK_BLOCK_PRIVATE_IPS": True, "WEBHOOK_REQUIRE_HTTPS": True}


def _llm(url: str = "http://ollama.test:11434/v1", key: str = "") -> dict[str, Any]:
    return {"kind": "llm", "settings": {"api": "openai_compat", "base_url": url, "api_key": key, "default_model": "m1"}}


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

    def test_it_stores_the_api_it_speaks_and_one_it_doesnt_name_is_refused_under_api(self) -> None:
        for api in (None, "anthropic"):
            settings = {k: v for k, v in _llm()["settings"].items() if k != "api"}
            if api is not None:
                settings["api"] = api
            with self.subTest(api=api):
                refused = self._create({"kind": "llm", "settings": settings}, status=400)
                self.assertIn("openai_compat", refused["api"][0])
        self.assertEqual(self._create(_llm())["settings"]["api"], "openai_compat")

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

    def test_a_local_llm_works_with_webhooks_kept_off_the_network(self) -> None:
        with override_settings(**WEBHOOKS_LOCKED, LLM_BLOCK_PRIVATE_IPS=False):
            self._create(_llm(url=LOCAL))
            usable = ConnectionService(account_id=self.account_id).usable_llm()
        self.assertEqual(getattr(usable.settings, "base_url", None), LOCAL)

    def test_llm_block_private_ips_refuses_it_on_save_and_on_use(self) -> None:
        with override_settings(LLM_BLOCK_PRIVATE_IPS=True):
            refused = self._create(_llm(url=LOCAL), status=400)
            self.assertIn("base_url", refused)
        self._create(_llm(url=LOCAL))
        with override_settings(LLM_BLOCK_PRIVATE_IPS=True), self.assertRaises(ConnectionNeeded) as caught:
            ConnectionService(account_id=self.account_id).usable_llm()
        self.assertEqual(caught.exception.problem, ConnectionProblem.RECONNECT)
        self.assertIn("blocked address (192.168.1.5)", str(caught.exception))

    def test_a_row_todays_checks_refuse_asks_for_its_settings_again_default_model_too(self) -> None:
        created = self._create(_llm())
        Connection.objects.filter(id=created["id"]).update(settings={**created["settings"], "default_model": ""})
        with self.assertRaises(ConnectionNeeded) as caught:
            ConnectionService(account_id=self.account_id).usable_llm()
        self.assertEqual(caught.exception.problem, ConnectionProblem.RECONNECT)
        self.assertEqual(caught.exception.fields, ("base_url", "api_key", "default_model", "reasoning_effort"))

    def test_another_accounts_connection_isnt_opened(self) -> None:
        theirs = self._create(_llm())
        user = SignupOperation(email="other@example.com", password="Str0ng-Passw0rd!").run()
        mine = AccountService.Global.primary_account_id_for(user_id=str(user.id))
        assert mine is not None
        row = Connection.objects.get(id=theirs["id"])
        with mock.patch.object(ConnectionService, "_open_secrets") as opened, self.assertRaises(ValueError):
            ConnectionService(account_id=mine).usable_of(row)
        opened.assert_not_called()


class OutboundPolicyTableTests(SimpleTestCase):
    def test_every_kind_has_a_policy(self) -> None:
        self.assertEqual(set(OUTBOUND_POLICIES), set(ConnectionKind))
