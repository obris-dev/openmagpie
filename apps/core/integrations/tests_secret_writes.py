"""A connection's secret is written as its own store's: an edit writes only
what changed (the key alone in place, the settings alone on the row, both as
a new secret the row switches to, the old one dropped), a failed write never
leaves a connection paired with the wrong secret, and an edit of a connection
deleted meanwhile is a 404 that brings nothing back."""

from typing import Any
from unittest import mock

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.models import Connection
from integrations.services import ConnectionChanged, ConnectionGone, ConnectionService
from integrations.testing import CHECK_OK, OPENBOWER_KEY, OPENBOWER_SERVER, openbower_body, with_check
from openmagpie_schema.connections import ConnectionInput, ConnectionKind
from vault.models import Secret


class ConnectionSecretWriteTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="writes@example.com", password="Str0ng-Passw0rd!").run()
        self.account_id = str(AccountService.Global.primary_account_id_for(user_id=str(user.id)))
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        with with_check(CHECK_OK):
            created = self.client.post("/v1/connections", openbower_body(), format="json").json()
        self.row = Connection.objects.get(id=created["id"])
        self.sealed = Secret.objects.get(id=self.row.secret_id).sealed

    def _edit(self, **body: Any) -> Connection:
        with with_check(CHECK_OK):
            resp = self.client.put(f"/v1/connections/{self.row.id}", openbower_body(**body), format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        return Connection.objects.get(id=self.row.id)

    def _key(self, row: Connection) -> str:
        return ConnectionService(account_id=self.account_id).settings_of(row).secrets()["api_key"]

    def test_a_new_key_alone_replaces_the_secret_in_place(self) -> None:
        row = self._edit(key="obw_new")
        # FAILS if a key-only edit takes a new secret (churn) or touches the row's settings.
        self.assertEqual((row.secret_id, row.settings), (self.row.secret_id, self.row.settings))
        self.assertEqual((self._key(row), Secret.objects.count()), ("obw_new", 1))

    def test_new_settings_alone_leave_the_secret_untouched(self) -> None:
        row = self._edit(server=f"{OPENBOWER_SERVER}/bower", key="***")
        self.assertEqual(row.settings, {"server_url": f"{OPENBOWER_SERVER}/bower"})
        # FAILS if the secret is rewritten when only the settings changed.
        self.assertEqual(row.secret_id, self.row.secret_id)
        self.assertEqual(Secret.objects.get(id=row.secret_id).sealed, self.sealed)

    def test_both_take_a_new_secret_and_drop_the_old_one(self) -> None:
        row = self._edit(server="https://other.example.com", key="obw_other")
        self.assertNotEqual(row.secret_id, self.row.secret_id)
        self.assertEqual(self._key(row), "obw_other")
        # FAILS if the replaced secret is left behind on the happy path.
        self.assertEqual(list(Secret.objects.values_list("id", flat=True)), [row.secret_id])

    def test_an_unchanged_edit_writes_nothing(self) -> None:
        row = self._edit(key="***")
        self.assertEqual((row.secret_id, row.updated_at), (self.row.secret_id, self.row.updated_at))
        self.assertEqual(Secret.objects.get(id=row.secret_id).sealed, self.sealed)

    def _edit_after_a_delete(self, settings: dict[str, str]) -> None:
        stale = Connection.objects.get(id=self.row.id)
        Connection.objects.filter(id=self.row.id).delete()
        data = ConnectionInput(kind=ConnectionKind.OPENBOWER, settings=settings)
        with with_check(CHECK_OK), self.assertRaises(ConnectionGone):
            ConnectionService(account_id=self.account_id).update(stale, data, dry_run=False)
        # FAILS if save()'s INSERT fallback re-creates the deleted connection.
        self.assertFalse(Connection.objects.exists())

    def test_a_key_edit_of_a_connection_deleted_meanwhile_is_refused(self) -> None:
        self._edit_after_a_delete({"server_url": OPENBOWER_SERVER, "api_key": "obw_new"})

    def test_a_settings_edit_of_a_connection_deleted_meanwhile_is_refused(self) -> None:
        self._edit_after_a_delete({"server_url": f"{OPENBOWER_SERVER}/bower", "api_key": "***"})

    def test_a_switch_for_a_connection_deleted_meanwhile_drops_its_new_secret(self) -> None:
        self._edit_after_a_delete({"server_url": "https://other.example.com", "api_key": "obw_other"})
        # Only the deleted connection's own secret (the sweep's) is left, not the new one.
        self.assertEqual(list(Secret.objects.values_list("id", flat=True)), [self.row.secret_id])

    def test_the_view_answers_an_edit_of_a_deleted_connection_with_404(self) -> None:
        original = ConnectionService.update

        def delete_first(service: ConnectionService, connection: Connection, data: Any, *, dry_run: bool) -> Any:
            Connection.objects.filter(id=connection.id).delete()
            return original(service, connection, data, dry_run=dry_run)

        with (
            with_check(CHECK_OK),
            mock.patch.object(ConnectionService, "update", autospec=True, side_effect=delete_first),
        ):
            resp = self.client.put(f"/v1/connections/{self.row.id}", openbower_body(key="obw_new"), format="json")
        self.assertEqual(resp.status_code, 404, resp.content)
        self.assertFalse(Connection.objects.exists())

    # Two edits racing: the one that read the row first and writes second is
    # refused, never merged over the other (its check is a network call, so
    # the window is real). `_racing` lands the other edit between this one's
    # read (and check) and its write.

    def _racing(self, other: dict[str, str], settings: dict[str, str]) -> None:
        original = ConnectionService._build_update
        raced = []

        def read_then_raced(service: ConnectionService, connection: Connection, data: Any) -> Any:
            built = original(service, connection, data)
            if not raced:
                raced.append(True)
                self._edit(**other)
            return built

        stale = Connection.objects.get(id=self.row.id)
        data = ConnectionInput(kind=ConnectionKind.OPENBOWER, settings=settings)
        with (
            with_check(CHECK_OK),
            mock.patch.object(ConnectionService, "_build_update", autospec=True, side_effect=read_then_raced),
            self.assertRaises(ConnectionChanged),
        ):
            ConnectionService(account_id=self.account_id).update(stale, data, dry_run=False)

    def test_a_settings_edit_racing_a_move_is_refused_never_paired_with_its_key(self) -> None:
        self._racing(
            {"server": "https://other.example.com", "key": "obw_other"},
            {"server_url": f"{OPENBOWER_SERVER}/bower", "api_key": "***"},
        )
        row = Connection.objects.get(id=self.row.id)
        # FAILS (the old server with the other server's key) if the row write isn't conditional.
        self.assertEqual(row.settings, {"server_url": "https://other.example.com"})
        self.assertEqual(self._key(row), "obw_other")

    def test_a_key_edit_racing_another_edit_is_refused_and_writes_no_key(self) -> None:
        self._racing(
            {"server": f"{OPENBOWER_SERVER}/bower", "key": "***"},
            {"server_url": OPENBOWER_SERVER, "api_key": "obw_late"},
        )
        row = Connection.objects.get(id=self.row.id)
        # FAILS if the in-place replace runs before (or without) claiming the row.
        self.assertEqual((row.settings, self._key(row)), ({"server_url": f"{OPENBOWER_SERVER}/bower"}, OPENBOWER_KEY))

    def test_the_view_answers_a_raced_edit_with_409(self) -> None:
        original = ConnectionService.update

        def edited_first(service: ConnectionService, connection: Connection, data: Any, *, dry_run: bool) -> Any:
            Connection.objects.filter(id=connection.id).update(updated_at=timezone.now())
            return original(service, connection, data, dry_run=dry_run)

        with (
            with_check(CHECK_OK),
            mock.patch.object(ConnectionService, "update", autospec=True, side_effect=edited_first),
        ):
            resp = self.client.put(f"/v1/connections/{self.row.id}", openbower_body(key="obw_new"), format="json")
        self.assertEqual(resp.status_code, 409, resp.content)
        self.assertIn("reload it and try again", resp.json()["detail"])

    def test_a_key_kept_for_another_server_is_a_new_secret(self) -> None:
        # The same key typed again with an address on another server: never
        # the saved secret kept (a concurrent key edit could land in it).
        row = self._edit(server="https://other.example.com", key=OPENBOWER_KEY)
        self.assertNotEqual(row.secret_id, self.row.secret_id)
        self.assertEqual(list(Secret.objects.values_list("id", flat=True)), [row.secret_id])
