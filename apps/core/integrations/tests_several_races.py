"""The one-default rule under writes that cross, each played out in turn
(the database's one-default index carries it, no lock): a first that finds
a default saved meanwhile is saved as not the default; a switch that finds
another made the default meanwhile is a 409, its clearing undone; a delete
of a row another write changed is a 409; a name taken meanwhile reads as the
name check; and a switch on a row changed meanwhile leaves the old default."""

from unittest import mock

from django.test import TestCase
from django.utils import timezone

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.models import Connection
from integrations.services import ConnectionChanged, ConnectionDefaultTaken, ConnectionRefused, ConnectionService
from integrations.tests_connections import with_check
from integrations.tests_llm_connections import OK
from openmagpie_schema.connections import ConnectionInput, ConnectionKind, OpenAICompatSettings
from vault.models import Secret

LAPTOP = OpenAICompatSettings(base_url="http://laptop.test:1234/v1", default_model="m1")
OLLAMA = OpenAICompatSettings(base_url="http://ollama.test:11434/v1", default_model="m1")


class SeveralRacesTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="races@example.com", password="Str0ng-Passw0rd!").run()
        account_id = AccountService.Global.primary_account_id_for(user_id=str(user.id))
        assert account_id is not None
        self.user_id = str(user.id)
        self.svc = ConnectionService(account_id=account_id)
        self.first = self.svc.seed(user_id=self.user_id, settings=OLLAMA, name="ollama")

    def _defaults(self) -> list[str]:
        return list(self.svc.rows(ConnectionKind.LLM).filter(is_default=True).values_list("name", flat=True))

    def _row(self, name: str, *, is_default: bool) -> Connection:
        """An unsaved row as a create builds it, its default as it read it."""
        settings = LAPTOP.public()
        return Connection(
            user_id=self.user_id,
            account_id=self.svc.account_id,
            kind="llm",
            name=name,
            is_default=is_default,
            settings=settings,
        )

    def _switch(self, connection: Connection) -> None:
        data = ConnectionInput(kind=ConnectionKind.LLM, settings=connection.settings, is_default=True)
        with with_check(OK):
            self.svc.update(connection, data, dry_run=False)

    def test_a_first_that_finds_a_default_saved_meanwhile_is_saved_as_not_the_default(self) -> None:
        late = self._row("laptop", is_default=True)  # it read no default
        self.svc._insert(late, LAPTOP, asked=False)
        self.assertFalse(Connection.objects.get(id=late.id).is_default)
        self.assertEqual(self._defaults(), ["ollama"])

    def test_one_asked_to_be_the_default_that_finds_another_made_it_meanwhile_is_a_409(self) -> None:
        secrets = Secret.objects.count()
        nothing_cleared = mock.patch.object(ConnectionService, "_clearing_default", return_value=lambda: None)
        with nothing_cleared, self.assertRaises(ConnectionDefaultTaken):
            self.svc._insert(self._row("laptop", is_default=True), LAPTOP, asked=True)
        self.assertEqual(self._defaults(), ["ollama"])
        self.assertEqual(Secret.objects.count(), secrets)  # its secret dropped

    def test_a_delete_of_a_row_another_write_changed_is_a_409(self) -> None:
        second = self.svc.seed(user_id=self.user_id, settings=LAPTOP, name="laptop")
        stale = Connection.objects.get(id=second.id)  # read as not the default
        self._switch(Connection.objects.get(id=second.id))
        # FAILS (laptop deleted, ollama cleared: no default) if the delete
        # takes the row whatever happened to it since it was read.
        with self.assertRaises(ConnectionChanged):
            self.svc.delete(stale)
        self.assertEqual(self._defaults(), ["laptop"])

    def test_a_switch_on_a_row_changed_meanwhile_leaves_the_old_default(self) -> None:
        second = self.svc.seed(user_id=self.user_id, settings=LAPTOP, name="laptop")
        stale = Connection.objects.get(id=second.id)
        Connection.objects.filter(id=second.id).update(name="renamed", updated_at=timezone.now())  # another edit
        # FAILS (the old default cleared, nothing made the default) if the
        # clearing isn't undone with the refused row write.
        with self.assertRaises(ConnectionChanged):
            self._switch(stale)
        self.assertEqual(self._defaults(), ["ollama"])

    def test_a_name_taken_meanwhile_reads_as_the_name_check(self) -> None:
        with self.assertRaises(ConnectionRefused) as caught:
            self.svc._insert(self._row("ollama", is_default=False), LAPTOP, asked=False)
        self.assertEqual(caught.exception.field, "name")
        self.assertIn('Another LLM connection is named "ollama"', str(caught.exception))
