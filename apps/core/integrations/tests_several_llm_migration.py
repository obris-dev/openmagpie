"""Migration 0004, run for real: an account's one LLM connection from
before it becomes the account's default, named for its address's host, so
its steps keep running on it; an OpenBower connection is left as it was."""

import ulid
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

BEFORE = [("integrations", "0003_llm_connection_seed")]
AFTER = [("integrations", "0004_several_llm_connections")]


def _migrate(targets):
    """The schema moved to `targets`; the models as of there."""
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    executor.loader.build_graph()
    return executor.loader.project_state(targets).apps


class SeveralLLMConnectionsMigrationTests(TransactionTestCase):
    def tearDown(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_each_accounts_llm_connection_is_named_and_its_default(self) -> None:
        old = _migrate(BEFORE).get_model("integrations", "Connection")
        llm_id, bower_id = str(ulid.ulid()), str(ulid.ulid())
        llm = {"base_url": "http://ollama.example.com:11434/v1", "api_key": "", "default_model": "m"}
        old.objects.create(
            id=llm_id, user_id="u", account_id="01ACCT", kind="openai_compat", settings=llm, secret_id="s1"
        )
        bower = {"server_url": "https://openbower.example.com"}
        old.objects.create(
            id=bower_id, user_id="u", account_id="01ACCT", kind="openbower", settings=bower, secret_id="s2"
        )
        new = _migrate(AFTER).get_model("integrations", "Connection")
        self.assertEqual(
            (new.objects.get(id=llm_id).name, new.objects.get(id=llm_id).is_default), ("ollama.example.com", True)
        )
        self.assertEqual((new.objects.get(id=bower_id).name, new.objects.get(id=bower_id).is_default), ("", False))
