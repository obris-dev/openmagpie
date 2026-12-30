"""`/v1/connections` for an LLM connection (`openai_compat`): checked with
the LLM before it's saved, a key left empty reads back empty and one that's set masked, and its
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
from integrations.testing import LLM_CHECK_OK, llm_body, with_check
from openmagpie_schema.connection_refusals import ConnectionProblem
from openmagpie_schema.connections import ConnectionKind

LOCAL = "http://192.168.1.5:11434/v1"
WEBHOOKS_LOCKED = {"WEBHOOK_BLOCK_PRIVATE_IPS": True, "WEBHOOK_REQUIRE_HTTPS": True}


class LLMConnectionTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="llm@example.com", password="Str0ng-Passw0rd!").run()
        account_id = AccountService.Global.primary_account_id_for(user_id=str(self.user.id))
        assert account_id is not None
        self.account_id: str = account_id
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _create(self, body: dict[str, Any], status: int = 201) -> dict[str, Any]:
        with with_check(LLM_CHECK_OK) as check:
            resp = self.client.post("/v1/connections", body, format="json")
        self.assertEqual(resp.status_code, status, resp.content)
        if status == 201:
            check.assert_called_once()
        return resp.json()

    def test_it_stores_the_api_it_speaks_and_one_it_doesnt_name_is_refused_under_api(self) -> None:
        for api in (None, "anthropic"):
            settings = {k: v for k, v in llm_body()["settings"].items() if k != "api"}
            if api is not None:
                settings["api"] = api
            with self.subTest(api=api):
                refused = self._create({"kind": "llm", "settings": settings}, status=400)
                self.assertIn("openai_compat", refused["api"][0])
        self.assertEqual(self._create(llm_body())["settings"]["api"], "openai_compat")

    def test_a_key_left_empty_reads_empty_and_one_set_is_masked(self) -> None:
        local = self._create(llm_body())
        self.assertEqual(local["settings"]["api_key"], "")
        body = {**llm_body(url="https://api.openai.test/v1", key="sk-test")}
        with with_check(LLM_CHECK_OK):
            resp = self.client.put(f"/v1/connections/{local['id']}", body, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["settings"]["api_key"], "***")
        llm = ConnectionService(account_id=self.account_id).usable_llm(None).settings
        self.assertEqual(getattr(llm, "api_key", None), "sk-test")

    def test_a_local_llm_works_with_webhooks_kept_off_the_network(self) -> None:
        with override_settings(**WEBHOOKS_LOCKED, LLM_BLOCK_PRIVATE_IPS=False):
            self._create(llm_body(url=LOCAL))
            usable = ConnectionService(account_id=self.account_id).usable_llm(None)
        self.assertEqual(getattr(usable.settings, "base_url", None), LOCAL)

    def test_llm_block_private_ips_refuses_it_on_save_and_on_use(self) -> None:
        with override_settings(LLM_BLOCK_PRIVATE_IPS=True):
            refused = self._create(llm_body(url=LOCAL), status=400)
            self.assertIn("base_url", refused)
        self._create(llm_body(url=LOCAL))
        with override_settings(LLM_BLOCK_PRIVATE_IPS=True), self.assertRaises(ConnectionNeeded) as caught:
            ConnectionService(account_id=self.account_id).usable_llm(None)
        self.assertEqual(caught.exception.problem, ConnectionProblem.RECONNECT)
        self.assertIn("blocked address (192.168.1.5)", str(caught.exception))

    def test_a_row_todays_checks_refuse_asks_for_its_settings_again_default_model_too(self) -> None:
        created = self._create(llm_body())
        Connection.objects.filter(id=created["id"]).update(settings={**created["settings"], "default_model": ""})
        with self.assertRaises(ConnectionNeeded) as caught:
            ConnectionService(account_id=self.account_id).usable_llm(None)
        self.assertEqual(caught.exception.problem, ConnectionProblem.RECONNECT)
        self.assertEqual(caught.exception.fields, ("base_url", "api_key", "default_model", "reasoning_effort"))

    def test_another_accounts_connection_isnt_opened(self) -> None:
        theirs = self._create(llm_body())
        user = SignupOperation(email="other@example.com", password="Str0ng-Passw0rd!").run()
        mine = AccountService.Global.primary_account_id_for(user_id=str(user.id))
        assert mine is not None
        row = Connection.objects.get(id=theirs["id"])
        with mock.patch.object(ConnectionService, "_open_secrets") as opened, self.assertRaises(ValueError):
            ConnectionService(account_id=mine).usable_of(row)
        opened.assert_not_called()

    def test_only_check_connection_looks_for_where_it_answers(self) -> None:
        found = LLM_CHECK_OK.model_copy(update={"ok": False, "answers_at": "http://ollama.test:11434/v1"})
        with with_check(found) as check:
            checked = self.client.post("/v1/connections/check", llm_body(), format="json").json()
        # FAILS (the drawer never offers an address) if its check doesn't look nearby.
        self.assertTrue(check.call_args.kwargs.get("nearby"))
        self.assertEqual(checked["answers_at"], "http://ollama.test:11434/v1")
        self._create(llm_body())
        with with_check(LLM_CHECK_OK) as check:
            self.client.post("/v1/connections", llm_body(name="other"), format="json")
        # FAILS (a save probing ports) if a save's check looks nearby too.
        self.assertFalse(check.call_args.kwargs.get("nearby"))


class OutboundPolicyTableTests(SimpleTestCase):
    def test_every_kind_has_a_policy(self) -> None:
        self.assertEqual(set(OUTBOUND_POLICIES), set(ConnectionKind))
