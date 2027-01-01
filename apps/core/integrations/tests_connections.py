"""`/v1/connections`: an account's OpenBower connection is checked with
OpenBower before it's saved, its key sealed at rest and masked on every
read, a masked key kept on an edit only at the same server (scheme, host,
port), one OpenBower connection per account, and a check that saves
nothing."""

import json
from typing import Any
from unittest import mock

from cryptography.fernet import Fernet
from django.forms.models import model_to_dict
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.models import Connection
from integrations.services import ConnectionService
from integrations.services._connection._rules import ConnectionRules
from integrations.testing import CHECK_OK, OPENBOWER_KEY, OPENBOWER_SERVER, llm_body, openbower_body, with_check
from openmagpie_schema.connection_checks import ConnectionCheckResponse
from openmagpie_schema.connections import ConnectionInput
from vault.models import Secret

REFUSED = ConnectionCheckResponse(ok=False, answered=True, error="OpenBower didn't accept this key.", field="api_key")


class ConnectionApiTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="conn@example.com", password="Str0ng-Passw0rd!").run()
        self.account_id = AccountService.Global.primary_account_id_for(user_id=str(self.user.id))
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _with_check(self, answer: ConnectionCheckResponse):
        return with_check(answer)

    def _create(self, **extra: Any) -> dict[str, Any]:
        with self._with_check(CHECK_OK):
            resp = self.client.post("/v1/connections", openbower_body(**extra), format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        return resp.json()

    def test_a_connection_is_checked_saved_sealed_and_masked(self) -> None:
        with self._with_check(CHECK_OK) as check:
            resp = self.client.post("/v1/connections", openbower_body(), format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(check.call_args.args[0].api_key, OPENBOWER_KEY)
        body = resp.json()
        self.assertEqual(
            (body["kind"], body["settings"]), ("openbower", {"server_url": OPENBOWER_SERVER, "api_key": "***"})
        )
        # A kind an account keeps one of has no name and no default.
        self.assertEqual((body["name"], body["is_default"]), ("", False))
        row = Connection.objects.get(id=body["id"])
        # FAILS if the key is stored in the clear anywhere on the row, or its
        # secret isn't the vault's, sealed and recording what holds it.
        self.assertEqual(row.settings, {"server_url": OPENBOWER_SERVER})
        self.assertNotIn(OPENBOWER_KEY, json.dumps(model_to_dict(row), default=str))
        secret = Secret.objects.get(id=row.secret_id)
        self.assertEqual(
            (secret.account_id, secret.owner_kind, secret.owner_id), (row.account_id, "connection", row.id)
        )
        self.assertNotIn(OPENBOWER_KEY, secret.sealed)
        self.assertNotIn(OPENBOWER_KEY, self.client.get(f"/v1/connections/{body['id']}").content.decode())

    def test_a_key_openbower_refuses_is_said_under_it_and_nothing_is_saved(self) -> None:
        with self._with_check(REFUSED):
            resp = self.client.post("/v1/connections", openbower_body(), format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json(), {"api_key": ["OpenBower didn't accept this key."]})
        self.assertFalse(Connection.objects.exists())
        # Check the key files the same refusal under the same name as a save.
        with self._with_check(REFUSED):
            checked = self.client.post("/v1/connections/check", openbower_body(), format="json").json()
        self.assertEqual(checked["field"], next(iter(resp.json())))

    def test_an_llm_is_checked_before_its_default_model_is_picked(self) -> None:
        body = llm_body()
        body["settings"]["default_model"] = ""
        with self._with_check(CHECK_OK) as check:
            checked = self.client.post("/v1/connections/check", body, format="json")
        self.assertEqual(checked.status_code, 200, checked.content)
        self.assertEqual(check.call_args.args[0].default_model, "")
        # Saving it still needs one, under its setting.
        with self._with_check(CHECK_OK):
            saved = self.client.post("/v1/connections", body, format="json")
        self.assertEqual(saved.status_code, 400, saved.content)
        self.assertEqual(list(saved.json()), ["default_model"])

    def test_a_dry_run_checks_and_saves_nothing(self) -> None:
        with self._with_check(CHECK_OK) as check:
            resp = self.client.post("/v1/connections?dry_run=true", openbower_body(), format="json")
        self.assertEqual((resp.status_code, resp.json()["dry_run"]), (200, True), resp.content)
        check.assert_called_once()
        self.assertFalse(Connection.objects.exists())
        self.assertFalse(Secret.objects.exists())

    def test_settings_that_dont_parse_are_said_under_settings(self) -> None:
        with self._with_check(CHECK_OK) as check:
            resp = self.client.post("/v1/connections", openbower_body(server="ftp://x", key="a b"), format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(set(resp.json()), {"server_url", "api_key"})
        check.assert_not_called()

    def test_an_address_with_a_sign_in_or_anything_after_hash_or_query_is_refused(self) -> None:
        for server, words in (
            ("https://admin:pw@openbower.example.com", "leave the username and password out"),
            ("https://openbower.example.com/#", "without # or ?"),
            ("https://openbower.example.com/?a=1", "without # or ?"),
            # FAILS (a 500: the HTTP client refuses it at the check's call) if it passes.
            ("https://openbower.example.com/\x01", "control character"),
            ("https://openbower.example.com/\x7f", "control character"),
            # Said as OpenBower's address, not as a "url" field it never named.
            ("openbower.example.com", "the address must be an http(s) URL with a host"),
        ):
            with self.subTest(server=server), self._with_check(CHECK_OK) as check:
                resp = self.client.post("/v1/connections", openbower_body(server=server), format="json")
            self.assertEqual(resp.status_code, 400, resp.content)
            (message,) = resp.json()["server_url"]
            self.assertIn(words, message)
            self.assertFalse(message.startswith("Value error"), message)
            # FAILS if a bad address reaches the check (or is saved).
            check.assert_not_called()
        self.assertFalse(Connection.objects.exists())

    def test_a_key_with_a_character_no_key_has_is_refused_before_any_call(self) -> None:
        for key in ("obw_\u200bsecret", "obw_\u201csecret\u201d", "obw_\x07secret"):
            with self.subTest(key=ascii(key)), self._with_check(CHECK_OK) as check:
                resp = self.client.post("/v1/connections", openbower_body(key=key), format="json")
            # FAILS (a 500 at the first call) if it reaches the request header.
            self.assertEqual(resp.status_code, 400, resp.content)
            self.assertIn("copy it again", resp.json()["api_key"][0])
            check.assert_not_called()

    def test_an_account_has_one_openbower_connection(self) -> None:
        self._create()
        with self._with_check(CHECK_OK):
            resp = self.client.post(
                "/v1/connections", openbower_body(server="https://other.example.com"), format="json"
            )
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("already connected", resp.json()["kind"][0])

    def test_two_connects_racing_past_the_check_get_the_same_refusal(self) -> None:
        self._create()
        # The second skips the service's own check, as a concurrent one would:
        # the database's one-per-kind key is what refuses it.
        with (
            mock.patch.object(ConnectionRules, "refuse_create"),
            self._with_check(CHECK_OK),
        ):
            resp = self.client.post(
                "/v1/connections", openbower_body(server="https://other.example.com"), format="json"
            )
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("already connected", resp.json()["kind"][0])
        self.assertEqual(Connection.objects.count(), 1)
        # FAILS if the refused create's secret is left behind.
        self.assertEqual(Secret.objects.count(), 1)

    def test_an_edit_leaving_the_key_masked_keeps_it_without_a_check(self) -> None:
        made = self._create()
        with self._with_check(REFUSED) as check:
            resp = self.client.put(f"/v1/connections/{made['id']}", openbower_body(key="***"), format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        check.assert_not_called()
        with self._with_check(CHECK_OK) as check:
            self.client.post(
                "/v1/connections/check", openbower_body(key="***", connection_id=made["id"]), format="json"
            )
        self.assertEqual(check.call_args.args[0].api_key, OPENBOWER_KEY)

    def test_a_masked_key_cant_follow_the_connection_to_another_server(self) -> None:
        made = self._create()
        # Another scheme, host or port is another place: the key isn't sent there.
        # (An explicit port 0 isn't the default port: FAILS if it reads as 443.)
        for server in (
            "https://other.example.com",
            "http://openbower.example.com",
            f"{OPENBOWER_SERVER}:8443",
            f"{OPENBOWER_SERVER}:0",
        ):
            with self.subTest(server=server), self._with_check(CHECK_OK):
                resp = self.client.put(
                    f"/v1/connections/{made['id']}", openbower_body(server=server, key="***"), format="json"
                )
                self.assertEqual(resp.status_code, 400, resp.content)
                self.assertEqual(
                    resp.json()["api_key"][0], "The address changed to a different server. Enter the API key again."
                )

    def test_a_masked_key_stays_with_the_same_server_written_another_way(self) -> None:
        made = self._create()
        # The default port, the host's case, a path: still the same server (as a webhook's secret).
        for server in (f"{OPENBOWER_SERVER}:443", "https://OpenBower.Example.com", f"{OPENBOWER_SERVER}/bower"):
            with self.subTest(server=server), self._with_check(CHECK_OK) as check:
                resp = self.client.put(
                    f"/v1/connections/{made['id']}", openbower_body(server=server, key="***"), format="json"
                )
                # FAILS (a 400 asking for the key) if the addresses are compared as text.
                self.assertEqual(resp.status_code, 200, resp.content)
                # The address changed, so it's checked, with the saved key.
                self.assertEqual(check.call_args.args[0].api_key, OPENBOWER_KEY)

    def test_a_new_key_is_checked_before_its_saved(self) -> None:
        made = self._create()
        with self._with_check(REFUSED):
            resp = self.client.put(f"/v1/connections/{made['id']}", openbower_body(key="obw_new"), format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        with self._with_check(CHECK_OK) as check:
            self.client.post(
                "/v1/connections/check", openbower_body(key="***", connection_id=made["id"]), format="json"
            )
        self.assertEqual(check.call_args.args[0].api_key, OPENBOWER_KEY)

    def test_a_masked_key_on_a_new_connection_is_refused(self) -> None:
        with self._with_check(CHECK_OK):
            resp = self.client.post("/v1/connections", openbower_body(key="***"), format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("api_key", resp.json())

    def test_the_kind_cant_change_and_an_unknown_kind_is_refused(self) -> None:
        resp = self.client.get("/v1/connections?kind=nope")
        self.assertEqual(resp.status_code, 400, resp.content)
        resp = self.client.post("/v1/connections", {**openbower_body(), "kind": "nope"}, format="json")
        self.assertEqual(resp.status_code, 400, resp.content)

    def test_list_by_kind_and_disconnect(self) -> None:
        made = self._create()
        listed = self.client.get("/v1/connections?kind=openbower").json()
        self.assertEqual([row["id"] for row in listed["items"]], [made["id"]])
        with self.captureOnCommitCallbacks(execute=True) as after_commit:
            self.assertEqual(self.client.delete(f"/v1/connections/{made['id']}").status_code, 204)
        # Its secret goes once the delete commits, not before.
        self.assertEqual(len(after_commit), 1)
        self.assertEqual(self.client.get(f"/v1/connections/{made['id']}").status_code, 404)
        # FAILS if its secret outlives it.
        self.assertFalse(Secret.objects.exists())

    def test_a_key_the_server_can_no_longer_open_is_asked_for_again(self) -> None:
        made = self._create()
        with override_settings(SECRETS_ENCRYPTION_KEY=Fernet.generate_key().decode()):
            with self._with_check(CHECK_OK) as check:
                resp = self.client.put(f"/v1/connections/{made['id']}", openbower_body(key="***"), format="json")
            self.assertEqual(resp.status_code, 400, resp.content)
            self.assertEqual(resp.json()["api_key"][0], "The saved API key can't be used anymore. Enter it again.")
            check.assert_not_called()
            # A new key reconnects it.
            with self._with_check(CHECK_OK):
                resp = self.client.put(f"/v1/connections/{made['id']}", openbower_body(key="obw_again"), format="json")
            self.assertEqual(resp.status_code, 200, resp.content)

    def test_a_saved_row_todays_checks_refuse_is_asked_for_again_not_a_500(self) -> None:
        made = self._create()
        # Saved before a stricter rule: an address today's check refuses.
        Connection.objects.filter(id=made["id"]).update(settings={"server_url": OPENBOWER_SERVER + "/#"})
        self.assertEqual(self.client.get(f"/v1/connections/{made['id']}").status_code, 200)
        with self._with_check(CHECK_OK) as check:
            resp = self.client.put(f"/v1/connections/{made['id']}", openbower_body(key="***"), format="json")
        # FAILS (a 500, or the stored row's error filed as the request's) if the row is read strictly.
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(
            resp.json()["api_key"][0], "The saved connection isn't valid anymore. Enter its address and API key again."
        )
        check.assert_not_called()
        with self._with_check(CHECK_OK):
            resp = self.client.put(f"/v1/connections/{made['id']}", openbower_body(key="obw_again"), format="json")
        self.assertEqual(resp.status_code, 200, resp.content)

    def test_the_service_never_opens_another_accounts_connection(self) -> None:
        made = Connection.objects.get(id=self._create()["id"])
        other = ConnectionService(account_id="01OTHERACCOUNT0000000000AA")
        # FAILS if a row from another account is opened (or kept from) anyway.
        with self.assertRaises(ValueError):
            other.settings_of(made)
        with self.assertRaises(ValueError):
            other.resolve(ConnectionInput.model_validate(openbower_body(key="***")), made)

    def test_another_accounts_connection_is_a_404(self) -> None:
        made = self._create()
        other = SignupOperation(email="other@example.com", password="Str0ng-Passw0rd!").run()
        client = APIClient()
        client.force_authenticate(user=other)
        for call in (client.get, client.delete):
            self.assertEqual(call(f"/v1/connections/{made['id']}").status_code, 404)
        resp = client.post("/v1/connections/check", openbower_body(key="***", connection_id=made["id"]), format="json")
        self.assertEqual(resp.status_code, 404, resp.content)
