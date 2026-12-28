"""`/v1/connections` for LLM connections (`openai_compat`): an account keeps
several, each named; its first is the default, and making another the
default clears it; the default can't be unset, or deleted while others are
left; a key left empty reads back empty, one that's set masked; and a
connection a step runs on can't be deleted (its Used by names the watch)."""

from typing import Any

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.models import Connection
from integrations.services import ConnectionService
from integrations.tests_connections import with_check
from openmagpie_schema.connections import ConnectionCheckResponse

OK = ConnectionCheckResponse(ok=True, models=["m1", "m2"])


def _llm(name: str, url: str = "http://ollama.test:11434/v1", key: str = "", **extra: Any) -> dict[str, Any]:
    settings = {"base_url": url, "api_key": key, "default_model": "m1"}
    return {"kind": "openai_compat", "name": name, "settings": settings, **extra}


class LLMConnectionTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="llm@example.com", password="Str0ng-Passw0rd!").run()
        account_id = AccountService.Global.primary_account_id_for(user_id=str(self.user.id))
        assert account_id is not None
        self.account_id: str = account_id
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _create(self, body: dict[str, Any], status: int = 201) -> dict[str, Any]:
        with with_check(OK):
            resp = self.client.post("/v1/connections", body, format="json")
        self.assertEqual(resp.status_code, status, resp.content)
        return resp.json()

    def _defaults(self) -> list[str]:
        return list(
            Connection.objects.filter(account_id=self.account_id, is_default=True).values_list("name", flat=True)
        )

    def test_several_each_named_the_first_the_default(self) -> None:
        home = self._create(_llm("Home"))
        away = self._create(_llm("Away", url="http://laptop.test:1234/v1"))
        self.assertEqual((home["is_default"], away["is_default"]), (True, False))
        self.assertEqual(self._defaults(), ["Home"])

    def test_a_name_is_needed_and_unique(self) -> None:
        self._create(_llm("Home"))
        self.assertIn("name", self._create(_llm(""), status=400))
        self.assertIn("already an LLM connection named Home", self._create(_llm("Home"), status=400)["name"][0])

    def test_making_another_the_default_clears_the_first(self) -> None:
        self._create(_llm("Home"))
        away = self._create(_llm("Away", is_default=True))
        self.assertTrue(away["is_default"])
        self.assertEqual(self._defaults(), ["Away"])

    def test_an_edit_that_leaves_name_and_default_out_keeps_them(self) -> None:
        home = self._create(_llm("Home"))
        body = {"kind": "openai_compat", "settings": {**home["settings"], "default_model": "m2"}}
        with with_check(OK):
            resp = self.client.put(f"/v1/connections/{home['id']}", body, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual((resp.json()["name"], resp.json()["is_default"]), ("Home", True))

    def test_the_default_cant_be_unset(self) -> None:
        home = self._create(_llm("Home"))
        with with_check(OK):
            resp = self.client.put(
                f"/v1/connections/{home['id']}", {**_llm("Home"), "is_default": False}, format="json"
            )
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("make another connection the default", resp.json()["is_default"][0])

    def test_the_default_goes_last(self) -> None:
        home = self._create(_llm("Home"))
        away = self._create(_llm("Away"))
        refused = self.client.delete(f"/v1/connections/{home['id']}")
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertIn("Make another connection the default first", refused.json()["is_default"][0])
        self.assertEqual(self.client.delete(f"/v1/connections/{away['id']}").status_code, 204)
        self.assertEqual(self.client.delete(f"/v1/connections/{home['id']}").status_code, 204)

    def test_a_key_left_empty_reads_empty_and_one_set_is_masked(self) -> None:
        local = self._create(_llm("Home"))
        hosted = self._create(_llm("OpenAI", url="https://api.openai.test/v1", key="sk-test"))
        self.assertEqual((local["settings"]["api_key"], hosted["settings"]["api_key"]), ("", "***"))
        llm = ConnectionService(account_id=self.account_id).usable_llm(hosted["id"]).settings
        self.assertEqual(getattr(llm, "api_key", None), "sk-test")

    def test_one_a_step_runs_on_isnt_deleted_and_its_used_by_names_the_watch(self) -> None:
        self._create(_llm("Home"))
        away = self._create(_llm("Away"))
        step = {"kind": "semantic_filter", "config": {"instructions": "x", "connection_id": away["id"]}}
        made = self.client.post(
            "/v1/watches", {"name": "Hiring watch", "feed_ids": [], "actions": [step]}, format="json"
        )
        self.assertEqual(made.status_code, 201, made.content)
        refused = self.client.delete(f"/v1/connections/{away['id']}")
        self.assertEqual(refused.status_code, 409, refused.content)
        self.assertEqual(refused.json()["error"], "connection_in_use")
        self.assertIn("Point the steps that use it at another connection or the default", refused.json()["detail"])
        used = self.client.get(f"/v1/connections/{away['id']}/used-by").json()
        self.assertEqual([use["watch_name"] for use in used["watches"]], ["Hiring watch"])

    def test_a_kind_kept_one_of_takes_no_name_or_default(self) -> None:
        body = {"kind": "openbower", "settings": {"server_url": "https://openbower.example.com", "api_key": "k"}}
        self.assertIn("name", self._create({**body, "name": "Mine"}, status=400))
        self.assertIn("is_default", self._create({**body, "is_default": True}, status=400))
