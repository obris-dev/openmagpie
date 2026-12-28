"""`GET /v1/engines`: the account's LLM connection with its status, and
the one a step runs on; none when the account has none."""

from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.services import ConnectionService
from openmagpie_schema.connections import ConnectionKind, OpenAICompatSettings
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
        self.assertEqual(resp.json(), {"items": [], "default_kind": "", "default_connection_id": None})

    def test_a_connection_that_cant_be_used_says_why_with_its_default_model(self) -> None:
        llm = OpenAICompatSettings(base_url="http://192.168.1.5:11434/v1", default_model="m1")
        self.svc.seed(user_id=self.user_id, settings=llm)
        with override_settings(LLM_BLOCK_PRIVATE_IPS=True):
            (item,) = self.client.get("/v1/engines").json()["items"]
        self.assertEqual((item["available"], item["default_model"]), (False, "m1"))
        self.assertIn("blocked address", item["unreachable_reason"])


class EngineStatusAccountTests(TestCase):
    """`engine_status` probes one account, and asks which when several have an LLM connection."""

    def setUp(self) -> None:
        self.accounts = []
        for n in range(2):
            user = SignupOperation(email=f"probe{n}@example.com", password="Str0ng-Passw0rd!").run()
            account_id = AccountService.Global.primary_account_id_for(user_id=str(user.id))
            assert account_id is not None
            llm = OpenAICompatSettings(base_url=f"http://llm{n}.test/v1", default_model="m1")
            ConnectionService(account_id=account_id).seed(user_id=str(user.id), settings=llm)
            self.accounts.append(account_id)

    def _statuses(self, *available: bool):
        answers = [EngineStatus(kind="openai_compat", default_model="m1", available=up) for up in available]
        return mock.patch(f"{ENGINE}.status", side_effect=answers)

    def test_engine_status_asks_which_account_when_several_have_one(self) -> None:
        with self.assertRaisesMessage(CommandError, "pass --account or --email"):
            call_command("engine_status", stdout=StringIO())

    def test_engine_status_probes_the_account_named_and_exits_1_when_its_llm_is_down(self) -> None:
        with self._statuses(False), self.assertRaises(CommandError):
            call_command("engine_status", "--account", self.accounts[0], stdout=StringIO())
        out = StringIO()
        with self._statuses(True):
            call_command("engine_status", "--account", self.accounts[1], stdout=out)
        self.assertIn("LLM reachable", out.getvalue())

    def test_one_account_with_two_connections_is_one_account_and_its_default_is_probed(self) -> None:
        mine = ConnectionService(account_id=self.accounts[0])
        laptop = OpenAICompatSettings(base_url="http://laptop.test/v1", default_model="m1")
        mine.seed(user_id="u", settings=laptop)
        theirs = ConnectionService(account_id=self.accounts[1])
        default = theirs.default_of(ConnectionKind.LLM)
        assert default is not None
        theirs.delete(default)
        out = StringIO()
        # FAILS ("Several accounts ...") if each connection counted as an account.
        with self._statuses(True):
            call_command("engine_status", stdout=out)
        self.assertIn("llm0.test: LLM reachable", out.getvalue())
        # The heartbeat counts the same way: two connections, one account.
        self.assertEqual(ConnectionService.Global.account_count(ConnectionKind.LLM), 1)

    def test_the_heartbeat_counts_accounts_with_an_llm_and_calls_none(self) -> None:
        from telemetry.management.commands.emit_telemetry_heartbeat import Command

        with (
            mock.patch("telemetry.client.get_client"),
            mock.patch("telemetry.events.heartbeat") as heartbeat,
            mock.patch(f"{ENGINE}.status") as status,
        ):
            call_command(Command())
        (props,) = heartbeat.call_args.args
        self.assertEqual(props["accounts_with_llm"], 2)
        self.assertNotIn("engine_reachable", props)
        status.assert_not_called()
