"""A saved signal's edit (a partial PATCH: a rename, or a new URL only for
the same signal, its columns read again), its refresh, its delete (it stays
in OpenBower), and the vault's part: what holds its secret, and a URL the
key can't open."""

import json
from datetime import timedelta
from typing import Any
from unittest import mock

from cryptography.fernet import Fernet
from django.utils import timezone
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from integrations.models import OpenBowerSignal
from integrations.openbower.services.signals import OpenBowerSignalService, signal_secret
from integrations.openbower.tests_signals import SHOWN, SIGNAL_URL, TOKEN, SignalApiCase, columns_answer
from vault.box import SecretBox
from vault.models import Secret
from vault.owners import SecretOwnerKind
from vault.services import SecretService
from vault.testing import reseal_as_is

ROTATED = SIGNAL_URL.replace(TOKEN, "tok_rotated_ingest")


class SignalEditTests(SignalApiCase):
    email = "edits@example.com"

    def setUp(self) -> None:
        super().setUp()
        self.signal = self.imported()
        self.row = OpenBowerSignal.objects.get(id=self.signal["id"])

    def patch(self, *, answer: Any = None, dry_run: bool = False, **body: Any):
        """A partial edit: only `body` is sent."""
        query = "?dry_run=true" if dry_run else ""
        with self.openbower(answer) as get:
            resp = self.client.patch(f"/v1/openbower/signals/{self.signal['id']}{query}", body, format="json")
        self.assertNotIn("tok_", resp.content.decode())
        return resp, get

    def url(self) -> str | None:
        self.row.refresh_from_db()
        return OpenBowerSignalService(account_id=self.account_id).webhook_url_of(self.row)

    def test_a_rename_sends_only_the_name_and_asks_openbower_nothing(self) -> None:
        secret = self.row.secret_id
        resp, get = self.patch(name="Hiring pipeline")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["name"], "Hiring pipeline")
        get.assert_not_called()
        self.assertEqual(self.url(), SIGNAL_URL)
        self.assertEqual(self.row.secret_id, secret)

    def test_a_rotated_url_on_the_same_server_replaces_the_secret_in_place(self) -> None:
        secret = self.row.secret_id
        resp, get = self.patch(webhook_url=ROTATED)
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(get.call_args.args[0], ROTATED)
        self.assertEqual(self.url(), ROTATED)
        # FAILS (a send reading the old pointer mid-switch) if a rotation swaps the secret.
        self.assertEqual(self.row.secret_id, secret)
        self.assertEqual(Secret.objects.count(), 1)

    def test_a_rotated_url_reads_the_columns_again(self) -> None:
        resp, _get = self.patch(webhook_url=ROTATED, answer=columns_answer(("c_new", "Role", "text")))
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual([c["label"] for c in resp.json()["columns"]], ["Role"])
        self.assertEqual(self.url(), ROTATED)
        self.assertEqual(Secret.objects.count(), 1)

    def test_another_signal_s_url_is_refused(self) -> None:
        resp, _get = self.patch(webhook_url=SIGNAL_URL.replace("01SIGNAL", "01OTHER"))
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json()["webhook_url"], ["This webhook URL is another signal's. Import it as its own."])
        self.assertEqual(self.url(), SIGNAL_URL)

    def test_the_masked_stand_in_is_never_taken_as_a_url(self) -> None:
        resp, get = self.patch(webhook_url=SHOWN)
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json()["webhook_url"], ["Enter the webhook URL, not ***."])
        get.assert_not_called()

    def test_an_edit_needs_something_to_change_and_put_is_gone(self) -> None:
        resp, _get = self.patch()
        self.assertEqual(resp.status_code, 400, resp.content)
        resp = self.client.put(f"/v1/openbower/signals/{self.signal['id']}", {"name": "x"}, format="json")
        self.assertEqual(resp.status_code, 405)

    def test_a_dry_run_says_what_it_would_save_and_saves_nothing(self) -> None:
        resp, _get = self.patch(name="Renamed", webhook_url=ROTATED, dry_run=True)
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["name"], "Renamed")
        self.row.refresh_from_db()
        self.assertEqual(self.row.name, "Hiring leads")
        self.assertEqual(self.url(), SIGNAL_URL)

    def test_a_rename_losing_the_race_for_a_name_names_the_new_one(self) -> None:
        self.imported("Taken", SIGNAL_URL.replace("01SIGNAL", "01TAKEN"))
        checked = OpenBowerSignalService._refuse_taken
        calls: list[int] = []

        def first_check_passes(svc: OpenBowerSignalService, **kwargs: Any) -> None:
            calls.append(1)
            if len(calls) > 1:
                checked(svc, **kwargs)

        with mock.patch.object(OpenBowerSignalService, "_refuse_taken", first_check_passes):
            resp, _get = self.patch(name="Taken")
        self.assertEqual(resp.status_code, 400, resp.content)
        # FAILS (it said "Another signal is named Hiring leads.") if the row keeps its old name.
        self.assertEqual(resp.json()["name"], ["Another signal is named Taken."])

    def test_a_rename_doesn_t_need_the_saved_url_a_refresh_asks_for_it_again(self) -> None:
        reseal_as_is(self.row.secret_id, SecretBox(Fernet.generate_key().decode()).seal(json.dumps({"x": 1})))
        resp, _get = self.patch(name="Renamed")
        self.assertEqual(resp.status_code, 200, resp.content)
        with self.openbower() as get:
            resp = self.client.post(f"/v1/openbower/signals/{self.signal['id']}/refresh")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json()["webhook_url"], ["The saved webhook URL can't be used anymore. Enter it again."])
        get.assert_not_called()
        resp, _get = self.patch(webhook_url=ROTATED)
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(self.url(), ROTATED)

    def test_a_refresh_reads_the_columns_again(self) -> None:
        with self.openbower(columns_answer(("c_company", "Company", "text"), ("c_notes", "Notes", "text"))) as get:
            resp = self.client.post(f"/v1/openbower/signals/{self.signal['id']}/refresh")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(get.call_args.args[0], SIGNAL_URL)
        self.assertEqual([c["label"] for c in resp.json()["columns"]], ["Company", "Notes"])
        self.row.refresh_from_db()
        self.assertEqual([c["key"] for c in self.row.columns], ["c_company", "c_notes"])

    def test_a_delete_drops_the_row_and_its_url(self) -> None:
        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.delete(f"/v1/openbower/signals/{self.signal['id']}")
        self.assertEqual(resp.status_code, 204)
        self.assertFalse(OpenBowerSignal.objects.exists())
        self.assertFalse(Secret.objects.exists())


class SignalVaultAndRaceTests(SignalApiCase):
    email = "vault@example.com"

    def setUp(self) -> None:
        super().setUp()
        self.signal = self.imported()
        self.row = OpenBowerSignal.objects.get(id=self.signal["id"])

    def test_the_sweep_keeps_a_saved_signal_s_url_and_drops_an_orphan(self) -> None:
        orphan = SecretService(account_id=self.account_id).create(
            signal_secret(SIGNAL_URL),
            user_id=self.user_id,
            owner_kind=SecretOwnerKind.OPENBOWER_SIGNAL,
            owner_id=str(self.row.id),
        )
        SecretService.Global.discard_orphans(now=timezone.now() + timedelta(hours=2))
        # FAILS (every saved signal's URL swept an hour after import) if the owner map is wrong.
        self.assertTrue(Secret.objects.filter(id=self.row.secret_id).exists())
        self.assertFalse(Secret.objects.filter(id=orphan).exists())

    def _stale(self) -> Any:
        """The view handed the row as it was before another edit wrote it."""
        stale = OpenBowerSignal.objects.get(id=self.row.id)
        OpenBowerSignal.objects.filter(id=self.row.id).update(updated_at=timezone.now() + timedelta(seconds=1))
        return mock.patch.object(OpenBowerSignalService, "get", return_value=stale)

    def test_an_edit_racing_another_is_a_409_never_merged(self) -> None:
        with self._stale():
            resp = self.client.patch(f"/v1/openbower/signals/{self.row.id}", {"name": "Late"}, format="json")
        self.assertEqual(resp.status_code, 409, resp.content)
        self.row.refresh_from_db()
        self.assertEqual(self.row.name, "Hiring leads")

    def test_a_refresh_racing_an_edit_is_a_409(self) -> None:
        with self._stale(), self.openbower(columns_answer(("c_new", "Role", "text"))):
            resp = self.client.post(f"/v1/openbower/signals/{self.row.id}/refresh")
        self.assertEqual(resp.status_code, 409, resp.content)

    def test_a_refresh_that_finds_nothing_new_writes_nothing(self) -> None:
        before = OpenBowerSignal.objects.get(id=self.row.id).updated_at
        with self.openbower():
            resp = self.client.post(f"/v1/openbower/signals/{self.row.id}/refresh")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(OpenBowerSignal.objects.get(id=self.row.id).updated_at, before)

    def test_another_account_can_t_edit_or_refresh_it(self) -> None:
        other = APIClient()
        other.force_authenticate(
            user=SignupOperation(email="other-edit@example.com", password="Str0ng-Passw0rd!").run()
        )
        url = f"/v1/openbower/signals/{self.row.id}"
        with self.openbower() as get:
            self.assertEqual(other.patch(url, {"name": "Mine"}, format="json").status_code, 404)
            self.assertEqual(other.post(f"{url}/refresh").status_code, 404)
        get.assert_not_called()
        self.row.refresh_from_db()
        self.assertEqual(self.row.name, "Hiring leads")
