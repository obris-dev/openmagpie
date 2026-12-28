"""The server's LLM settings (`ENGINE_*`) handed off once: to every account
there when an upgraded server starts, else to a new install's first account
as it signs up; never again after, and not at all without an address and a
model."""

from django.core.management import call_command
from django.test import TestCase, override_settings

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.models import Connection, ConnectionSeed
from integrations.services import ConnectionService
from openmagpie_schema.connections import ConnectionKind

LLM = {"ENGINE_BASE_URL": "http://ollama.test:11434/v1", "ENGINE_MODEL": "qwen3.5:9b", "ENGINE_API_KEY": ""}


def _signup(email: str) -> str:
    user = SignupOperation(email=email, password="Str0ng-Passw0rd!").run()
    account_id = AccountService.Global.primary_account_id_for(user_id=str(user.id))
    assert account_id is not None
    return account_id


class LLMSeedTests(TestCase):
    def test_an_upgraded_servers_accounts_each_get_one_once(self) -> None:
        first, second = _signup("a@example.com"), _signup("b@example.com")  # before the settings were read
        with override_settings(**LLM):
            call_command("seed_llm_connections")
            call_command("seed_llm_connections")
        rows = Connection.objects.filter(kind="openai_compat")
        self.assertEqual(sorted(rows.values_list("account_id", flat=True)), sorted([first, second]))
        connection = ConnectionService(account_id=first).find_by_kind(ConnectionKind.OPENAI_COMPAT)
        assert connection is not None
        self.assertEqual(connection.settings["default_model"], "qwen3.5:9b")

    @override_settings(**LLM)
    def test_a_new_installs_first_account_gets_it_and_no_later_one(self) -> None:
        call_command("seed_llm_connections")  # the first start: no account yet, nothing spent
        self.assertFalse(ConnectionSeed.objects.exists())
        first = _signup("first@example.com")
        later = _signup("later@example.com")
        self.assertIsNotNone(ConnectionService(account_id=first).find_by_kind(ConnectionKind.OPENAI_COMPAT))
        self.assertIsNone(ConnectionService(account_id=later).find_by_kind(ConnectionKind.OPENAI_COMPAT))

    @override_settings(ENGINE_BASE_URL="http://ollama.test:11434/v1", ENGINE_MODEL="")
    def test_no_model_hands_nothing_off_and_leaves_it_unspent(self) -> None:
        _signup("nomodel@example.com")
        call_command("seed_llm_connections")
        self.assertFalse(Connection.objects.exists())
        self.assertFalse(ConnectionSeed.objects.exists())
