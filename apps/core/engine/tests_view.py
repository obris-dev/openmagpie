"""`GET /v1/engines`: the account's LLM connections with their statuses as
last checked (no call to any LLM), and the one a step runs on; none when the
account has none."""

from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from common.locks import connection_check_lock
from integrations.services import ConnectionGone, ConnectionService
from integrations.testing import LLM_CHECK_OK, REPORT_CHECK
from openmagpie_schema.connections import ConnectionCheckResponse, ConnectionKind, OpenAICompatSettings

CHECK = REPORT_CHECK


class EngineListViewTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="engines@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        self.user_id = str(user.id)
        account_id = AccountService.Global.primary_account_id_for(user_id=self.user_id)
        assert account_id is not None
        self.svc = ConnectionService(account_id=account_id)

    def test_lists_the_accounts_connection_as_last_checked_with_no_call(self) -> None:
        llm = OpenAICompatSettings(base_url="http://home.test/v1", default_model="m1")
        home = self.svc.seed(user_id=self.user_id, settings=llm)
        checked = ConnectionCheckResponse(ok=True, models=["m1"])
        with mock.patch(CHECK, return_value=mock.Mock(run=mock.Mock(return_value=checked))):
            self.svc.reports.check_now(home)
        with mock.patch(CHECK) as check:
            resp = self.client.get("/v1/engines")
        # FAILS if the list calls the LLM.
        check.assert_not_called()
        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        self.assertEqual((body["default_connection_id"], body["default_kind"]), (str(home.id), "openai_compat"))
        (item,) = body["items"]
        self.assertEqual((item["available"], item["available_models"], item["checking"]), (True, ["m1"], False))
        self.assertIsNotNone(item["checked_at"])

    def test_the_default_never_checked_is_checked_on_the_first_read_once(self) -> None:
        llm = OpenAICompatSettings(base_url="http://home.test/v1", default_model="m1")
        self.svc.seed(user_id=self.user_id, settings=llm)
        checked = ConnectionCheckResponse(ok=True, models=["m1", "m2"])
        with mock.patch(CHECK, return_value=mock.Mock(run=mock.Mock(return_value=checked))) as check:
            (first,) = self.client.get("/v1/engines").json()["items"]
            (second,) = self.client.get("/v1/engines").json()["items"]
        # FAILS (0 calls, nothing known) without the read-through; (2 calls) if a known one is asked again.
        self.assertEqual(check.call_count, 1)
        self.assertEqual((first["available"], first["available_models"]), (True, ["m1", "m2"]))
        self.assertEqual(second["checked_at"], first["checked_at"])

    def test_a_default_deleted_while_its_first_check_runs_lists_whats_left(self) -> None:
        llm = OpenAICompatSettings(base_url="http://home.test/v1", default_model="m1")
        home = self.svc.seed(user_id=self.user_id, settings=llm)
        deleted = mock.Mock(side_effect=ConnectionGone(f"no connection {home.id}"))
        with mock.patch.object(type(self.svc.reports), "check_now", deleted):
            resp = self.client.get("/v1/engines")
        # FAILS (a 500) if a default deleted mid-read isn't caught.
        self.assertEqual(resp.status_code, 200, resp.content)

    def test_one_not_checked_yet_that_isnt_the_default_waits_for_the_pass(self) -> None:
        home = OpenAICompatSettings(base_url="http://home.test/v1", default_model="m1")
        laptop = OpenAICompatSettings(base_url="http://laptop.test/v1", default_model="m1")
        default = self.svc.seed(user_id=self.user_id, settings=home)
        other = self.svc.seed(user_id=self.user_id, settings=laptop)
        self.assertTrue(default.is_default)
        with mock.patch(CHECK, return_value=mock.Mock(run=mock.Mock(return_value=ConnectionCheckResponse(ok=True)))):
            body = self.client.get("/v1/engines").json()
        unchecked = next(item for item in body["items"] if item["connection_id"] == str(other.id))
        self.assertEqual(
            (
                unchecked["available"],
                unchecked["checked_at"],
                unchecked["unreachable_reason"],
                unchecked["default_model"],
            ),
            (False, None, None, "m1"),
        )

    def test_one_being_checked_says_so(self) -> None:
        llm = OpenAICompatSettings(base_url="http://home.test/v1", default_model="m1")
        home = self.svc.seed(user_id=self.user_id, settings=llm)
        with connection_check_lock(str(home.id)), mock.patch(CHECK) as check:
            (item,) = self.client.get("/v1/engines").json()["items"]
        # A check already running is left to finish: no second call to its LLM.
        check.assert_not_called()
        self.assertEqual((item["checking"], item["checked_at"]), (True, None))

    def test_none_is_an_empty_list(self) -> None:
        resp = self.client.get("/v1/engines")
        self.assertEqual(resp.json(), {"items": [], "default_kind": "", "default_connection_id": None})

    def test_a_connection_that_cant_be_used_says_why_once_checked(self) -> None:
        llm = OpenAICompatSettings(base_url="http://192.168.1.5:11434/v1", default_model="m1")
        home = self.svc.seed(user_id=self.user_id, settings=llm)
        with override_settings(LLM_BLOCK_PRIVATE_IPS=True), mock.patch(CHECK) as check:
            self.svc.reports.check_now(home)
            (item,) = self.client.get("/v1/engines").json()["items"]
        check.assert_not_called()
        self.assertEqual((item["available"], item["default_model"]), (False, "m1"))
        self.assertIn("blocked address", item["unreachable_reason"])


class EngineStatusAccountTests(TestCase):
    """`engine_status` checks one account's default LLM connection and keeps
    the answer, and asks which account when several have one."""

    def setUp(self) -> None:
        self.accounts = []
        for n in range(2):
            user = SignupOperation(email=f"probe{n}@example.com", password="Str0ng-Passw0rd!").run()
            account_id = AccountService.Global.primary_account_id_for(user_id=str(user.id))
            assert account_id is not None
            llm = OpenAICompatSettings(base_url=f"http://llm{n}.test/v1", default_model="m1")
            ConnectionService(account_id=account_id).seed(user_id=str(user.id), settings=llm)
            self.accounts.append(account_id)

    def _reports(self, *available: bool):
        answers = [
            LLM_CHECK_OK if up else ConnectionCheckResponse(ok=False, error="can't reach it") for up in available
        ]
        operation = mock.MagicMock()
        operation.return_value.run.side_effect = answers
        return mock.patch(CHECK, operation)

    def test_engine_status_asks_which_account_when_several_have_one(self) -> None:
        with self.assertRaisesMessage(CommandError, "pass --account or --email"):
            call_command("engine_status", stdout=StringIO())

    def test_engine_status_probes_the_account_named_and_exits_1_when_its_llm_is_down(self) -> None:
        with self._reports(False), self.assertRaises(CommandError):
            call_command("engine_status", "--account", self.accounts[0], stdout=StringIO())
        out = StringIO()
        with self._reports(True):
            call_command("engine_status", "--account", self.accounts[1], stdout=out)
        self.assertIn("LLM reachable", out.getvalue())
        default = ConnectionService(account_id=self.accounts[1]).default_of(ConnectionKind.LLM)
        assert default is not None
        # FAILS (None) if engine_status asks and forgets: its answer is the connection's status.
        self.assertEqual((default.reported or {}).get("models"), ["m1", "m2"])

    def test_engine_status_exits_1_when_its_llm_answers_but_refuses_its_settings(self) -> None:
        refused = ConnectionCheckResponse(ok=False, answered=True, error="The key was refused.", field="api_key")
        operation = mock.MagicMock()
        operation.return_value.run.return_value = refused
        # FAILS (exits 0, "LLM reachable") if a refused key passes the quickstart's gate.
        with mock.patch(CHECK, operation), self.assertRaisesMessage(CommandError, "The key was refused."):
            call_command("engine_status", "--account", self.accounts[0], stdout=StringIO())

    def test_engine_status_waits_for_a_check_already_running_then_answers(self) -> None:
        default = ConnectionService(account_id=self.accounts[0]).default_of(ConnectionKind.LLM)
        assert default is not None
        held = connection_check_lock(str(default.id))
        held.__enter__()
        out = StringIO()

        def the_other_check_ends(_seconds: float) -> None:
            held.__exit__(None, None, None)

        with self._reports(True), mock.patch("engine.management.commands.engine_status.time.sleep") as sleep:
            sleep.side_effect = the_other_check_ends
            call_command("engine_status", "--account", self.accounts[0], stdout=out)
        # FAILS (exit 1, "running now") if a check already running reads as no LLM answering.
        self.assertIn("LLM reachable", out.getvalue())
        sleep.assert_called_once()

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
        with self._reports(True):
            call_command("engine_status", stdout=out)
        self.assertIn("llm0.test: LLM reachable", out.getvalue())
        # The heartbeat counts the same way: two connections, one account.
        self.assertEqual(ConnectionService.Global.account_count(ConnectionKind.LLM), 1)

    def test_the_heartbeat_counts_accounts_with_an_llm_and_calls_none(self) -> None:
        from telemetry.management.commands.emit_telemetry_heartbeat import Command

        with (
            mock.patch("telemetry.client.get_client"),
            mock.patch("telemetry.events.heartbeat") as heartbeat,
            mock.patch(CHECK) as status,
        ):
            call_command(Command())
        (props,) = heartbeat.call_args.args
        self.assertEqual(props["accounts_with_llm"], 2)
        self.assertNotIn("engine_reachable", props)
        status.assert_not_called()
