"""Migration 0003, run for real: each account a server has (not a service
account) gets the server's LLM settings as its connection, its key sealed
the way the app opens it; an address without a model stops the upgrade
(and a new install, with no accounts yet, migrates); undone, the connections
and their secrets go."""

import importlib

import ulid
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import SimpleTestCase, TransactionTestCase, override_settings

from integrations.operations.seed import LLMConnectionSeedOperation
from integrations.services import ConnectionService
from openmagpie_schema.connections import OpenAICompatSettings, ReasoningEffort

_MIGRATION = importlib.import_module("integrations.migrations.0003_llm_connections_from_settings")

BEFORE = [("integrations", "0002_openbowersignal"), ("accounts", "0001_initial"), ("vault", "0001_initial")]
AFTER = [("integrations", "0003_llm_connections_from_settings")]
LLM = {
    "ENGINE_BASE_URL": "https://llm.example.com/v1/",
    "ENGINE_API_KEY": "sk-test",
    "ENGINE_MODEL": "m1",
    "ENGINE_REASONING_EFFORT": "low",
}


def _executor() -> MigrationExecutor:
    return MigrationExecutor(connection)


def _migrate(targets):
    """The schema moved to `targets`; the models as of there."""
    executor = _executor()
    executor.migrate(targets)
    executor.loader.build_graph()
    return executor.loader.project_state(targets).apps


class LLMSettingsMigrationTests(TransactionTestCase):
    def tearDown(self) -> None:
        executor = _executor()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def _accounts(self, apps) -> tuple[str, str]:
        """An account with an owner, and a service account with one."""
        account, profile = apps.get_model("accounts", "Account"), apps.get_model("accounts", "UserProfile")
        person, service = str(ulid.ulid()), str(ulid.ulid())
        account.objects.create(id=person, name="Person")
        account.objects.create(id=service, name="Service", is_service_account=True)
        for account_id in (person, service):
            profile.objects.create(
                id=str(ulid.ulid()), user_id=str(ulid.ulid()), account_id=account_id, role="owner", status="active"
            )
        return person, service

    @override_settings(**LLM)
    def test_each_account_gets_one_the_app_can_open_and_undone_they_go(self) -> None:
        person, _service = self._accounts(_migrate(BEFORE))
        new = _migrate(AFTER)
        rows = new.get_model("integrations", "Connection").objects.filter(kind="llm")
        self.assertEqual(list(rows.values_list("account_id", flat=True)), [person])
        _executor().migrate(_executor().loader.graph.leaf_nodes())
        opened = ConnectionService(account_id=person).usable_llm().settings
        expected = OpenAICompatSettings(
            base_url="https://llm.example.com/v1",
            api_key="sk-test",
            default_model="m1",
            reasoning_effort=ReasoningEffort.LOW,
        )
        self.assertEqual(opened, expected)
        undone = _migrate(BEFORE)
        self.assertFalse(undone.get_model("integrations", "Connection").objects.exists())
        self.assertFalse(undone.get_model("vault", "Secret").objects.exists())

    @override_settings(**{**LLM, "ENGINE_MODEL": ""})
    def test_an_address_without_a_model_stops_the_upgrade_saying_so(self) -> None:
        self._accounts(_migrate(BEFORE))
        with self.assertRaises(_MIGRATION.NoModel) as caught:
            _migrate(AFTER)
        self.assertIn("Set ENGINE_MODEL", str(caught.exception))

    @override_settings(**{**LLM, "ENGINE_MODEL": ""})
    def test_a_new_install_without_a_model_migrates(self) -> None:
        new = _migrate(AFTER)
        self.assertFalse(new.get_model("integrations", "Connection").objects.exists())


GOOD = {"ENGINE_BASE_URL": "http://ollama.test:11434/v1", "ENGINE_API_KEY": "", "ENGINE_MODEL": "m1"}


class FrozenChecksTests(SimpleTestCase):
    """The migration's own copy of a connection's checks takes and refuses
    what the app's does (`LLMConnectionSeedOperation`, through `OpenAICompatSettings`),
    so an upgrade and a fresh install hand off the same settings. If this
    fails after a change to the app's checks, the migration's copy follows."""

    CASES = [
        {},
        {"ENGINE_API_KEY": "sk-test"},
        {"ENGINE_BASE_URL": "https://api.openai.test/v1/"},
        {"ENGINE_BASE_URL": "http://[2001:db8::1]:8080/v1"},
        {"ENGINE_REASONING_EFFORT": "high"},
        {"ENGINE_REASONING_EFFORT": "very-high"},
        {"ENGINE_BASE_URL": "http://:secret@ollama.test/v1"},
        {"ENGINE_BASE_URL": "http://me:secret@ollama.test/v1"},
        {"ENGINE_BASE_URL": "http://ollama.test:99999/v1"},
        {"ENGINE_BASE_URL": "http://olla ma.test/v1"},
        {"ENGINE_BASE_URL": "http://ollama.test\\v1"},
        {"ENGINE_BASE_URL": "http://ollama.test/v1\x07"},
        {"ENGINE_BASE_URL": "http://ollama.test/v1?x=1"},
        {"ENGINE_BASE_URL": "http://ollama.test/v1#x"},
        {"ENGINE_BASE_URL": "ftp://ollama.test/v1"},
        {"ENGINE_BASE_URL": "http:///v1"},
        {"ENGINE_BASE_URL": "http://ollama.test/" + "v" * 2048},
        {"ENGINE_API_KEY": "sk test"},
        {"ENGINE_API_KEY": "sk-caf\u00e9"},
        {"ENGINE_API_KEY": "k" * 4097},
        {"ENGINE_MODEL": "m" * 256},
        {"ENGINE_MODEL": "m\x00"},
    ]

    def test_the_migration_hands_off_what_the_app_would(self) -> None:
        for case in self.CASES:
            with self.subTest(case=case), override_settings(**{**GOOD, "ENGINE_REASONING_EFFORT": "", **case}):
                app = LLMConnectionSeedOperation.handed_off_settings()
                expected = None if app is None else (app.public(), app.secrets())
                # FAILS (naming the case) when the migration takes or refuses settings the app doesn't.
                self.assertEqual(_MIGRATION._llm_settings(), expected)

    def test_the_migrations_reasoning_values_are_the_apps(self) -> None:
        self.assertEqual(set(_MIGRATION.EFFORTS), {effort.value for effort in ReasoningEffort})
