"""Migration 0004, run for real: an account's LLM connection from before it
becomes the account's default, named for its address's host; another kind's
stays nameless and no default; afterwards the database holds one default per
account and kind. Undoing it is refused
while an account keeps two of a kind, and its frozen naming is the app's."""

import importlib

import ulid
from django.db import IntegrityError, transaction
from django.test import TransactionTestCase

from common.migration_testing import migrate_to, migrate_to_latest
from openmagpie_schema.connections import connection_name_for

BEFORE = [("integrations", "0003_llm_connections_from_settings")]
AFTER = [("integrations", "0004_several_connections")]


class SeveralConnectionsMigrationTests(TransactionTestCase):
    def tearDown(self) -> None:
        migrate_to_latest()

    def _row(self, apps, account_id: str, kind: str, settings: dict) -> str:
        row_id, user_id = str(ulid.ulid()), str(ulid.ulid())
        secret = apps.get_model("vault", "Secret").objects.create(
            id=str(ulid.ulid()),
            user_id=user_id,
            account_id=account_id,
            owner_kind="connection",
            owner_id=row_id,
            sealed="x",
        )
        row = apps.get_model("integrations", "Connection").objects.create(
            id=row_id,
            user_id=user_id,
            account_id=account_id,
            kind=kind,
            settings=settings,
            secret_id=secret.id,
        )
        return str(row.id)

    def test_an_llm_connection_becomes_the_named_default_and_another_kind_stays_as_it_was(self) -> None:
        apps = migrate_to(BEFORE)
        account = str(ulid.ulid())
        llm = self._row(apps, account, "llm", {"api": "openai_compat", "base_url": "http://ollama.test:11434/v1"})
        bower = self._row(apps, account, "openbower", {"server_url": "https://openbower.example.com"})

        apps = migrate_to(AFTER)
        rows = apps.get_model("integrations", "Connection").objects
        # FAILS without the data step: the LLM connection would be nameless and
        # no default, so its steps would have nothing to run on.
        self.assertEqual(rows.filter(id=llm).values_list("name", "is_default").get(), ("ollama.test:11434", True))
        self.assertEqual(rows.filter(id=bower).values_list("name", "is_default").get(), ("", False))

        second = self._row(apps, account, "llm", {"base_url": "http://laptop.test:1234/v1"})
        with self.assertRaisesMessage(IntegrityError, "uniq_connection_default"), transaction.atomic():
            rows.filter(id=second).update(is_default=True, name="laptop")

    def test_undoing_it_is_refused_while_an_account_keeps_two_of_a_kind(self) -> None:
        apps = migrate_to(AFTER)
        account = str(ulid.ulid())
        first = self._row(apps, account, "llm", {"base_url": "http://ollama.test:11434/v1"})
        rows = apps.get_model("integrations", "Connection").objects
        rows.filter(id=first).update(name="ollama", is_default=True)
        second = self._row(apps, account, "llm", {"base_url": "http://laptop.test:1234/v1"})
        rows.filter(id=second).update(name="laptop")
        # FAILS (a raw IntegrityError on the restored unique key) if the undo isn't refused first.
        with self.assertRaisesMessage(RuntimeError, f"Account {account} has 2 llm connections"):
            migrate_to(BEFORE)
        rows.filter(id=second).delete()
        migrate_to(BEFORE)  # one of each: undone

    def test_its_frozen_naming_is_the_apps(self) -> None:
        frozen = importlib.import_module("integrations.migrations.0004_several_connections")
        cases = {
            "http://ollama.test:11434/v1": "ollama.test:11434",
            "https://api.openai.com/v1": "api.openai.com",
            "http://[::1]:1234/v1": "[::1]:1234",
            "http://localhost:99999/v1": "localhost",
            "": "LLM",
        }
        for address, name in cases.items():
            with self.subTest(address=address):
                self.assertEqual(frozen.name_for(address), name)
                self.assertEqual(connection_name_for(address, fallback=frozen.FALLBACK_NAME), name)
