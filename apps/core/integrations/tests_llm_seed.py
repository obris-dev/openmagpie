"""A new install's first account gets the server's LLM settings (`ENGINE_*`)
as its connection when it signs up; an account after it doesn't, two at
once give it to one, and none does without an address and a model."""

import threading

from django import db
from django.db import transaction
from django.test import TestCase, TransactionTestCase, override_settings

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.models import Connection
from integrations.services import ConnectionService
from openmagpie_schema.connections import ConnectionKind

LLM = {"ENGINE_BASE_URL": "http://ollama.test:11434/v1", "ENGINE_MODEL": "qwen3.5:9b", "ENGINE_API_KEY": ""}


def _signup(email: str) -> str:
    user = SignupOperation(email=email, password="Str0ng-Passw0rd!").run()
    account_id = AccountService.Global.primary_account_id_for(user_id=str(user.id))
    assert account_id is not None
    return account_id


class LLMSeedTests(TestCase):
    @override_settings(**LLM)
    def test_the_first_account_gets_it_and_no_later_one(self) -> None:
        first = _signup("first@example.com")
        later = _signup("later@example.com")
        connection = ConnectionService(account_id=first).default_of(ConnectionKind.LLM)
        assert connection is not None
        self.assertEqual(connection.settings["default_model"], "qwen3.5:9b")
        # Named for its host, and the account's default.
        self.assertEqual((connection.name, connection.is_default), ("ollama.test:11434", True))
        self.assertFalse(ConnectionService(account_id=later).rows(ConnectionKind.LLM).exists())

    @override_settings(ENGINE_BASE_URL="http://ollama.test:11434/v1", ENGINE_MODEL="")
    def test_no_model_hands_nothing_off(self) -> None:
        _signup("nomodel@example.com")
        self.assertFalse(Connection.objects.exists())


class FirstSignupRaceTests(TransactionTestCase):
    """Two first signups at once: the second waits for the first to commit,
    then isn't the server's only account, so only one gets the settings."""

    @override_settings(**LLM)
    def test_only_one_of_two_signups_at_once_gets_it(self) -> None:
        holding, release = threading.Event(), threading.Event()
        finished: list[str] = []

        def first() -> None:
            try:
                with transaction.atomic():
                    _signup("race1@example.com")
                    holding.set()  # the lock is held until this commits
                    release.wait(10)
                finished.append("first")
            finally:
                db.connection.close()

        def second() -> None:
            try:
                with transaction.atomic():
                    _signup("race2@example.com")
                finished.append("second")
            finally:
                db.connection.close()

        one = threading.Thread(target=first)
        one.start()
        self.assertTrue(holding.wait(10))
        two = threading.Thread(target=second)
        two.start()
        two.join(0.5)
        # FAILS (both get the operator's LLM) if the second doesn't wait for the first.
        self.assertTrue(two.is_alive(), "the second signup didn't wait for the first")
        release.set()
        one.join(10)
        two.join(10)
        self.assertEqual(finished, ["first", "second"])
        self.assertEqual(Connection.objects.count(), 1)
