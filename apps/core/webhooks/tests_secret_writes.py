"""A saved webhook's target is written as its own store's: an edit writes only
what changed (a change `shown` doesn't show replaces the secret in place, a
name alone the row, a change it shows takes a new secret the row switches to,
the old one dropped); a refused or failed write leaves the webhook as it was
and no new secret behind; an edit of a webhook deleted meanwhile brings
nothing back."""

from typing import Any
from unittest import mock

from django.test import TestCase
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from openmagpie_schema.webhooks import WebhookInput
from vault.models import Secret
from webhooks.models import Webhook
from webhooks.services import WebhookChanged, WebhookGone, WebhookService
from webhooks.testing import stored_target
from webhooks.tests import URL, _body


class WebhookSecretWriteTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="hookwrites@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        created = self.client.post("/v1/webhooks", _body(), format="json").json()
        self.row = Webhook.objects.get(id=created["id"])
        self.sealed = Secret.objects.get(id=self.row.secret_id).sealed

    def _edit(self, **fields: Any) -> Webhook:
        resp = self.client.put(f"/v1/webhooks/{self.row.id}", _body(**fields), format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        return Webhook.objects.get(id=self.row.id)

    def test_a_change_shown_doesnt_show_replaces_the_secret_in_place(self) -> None:
        row = self._edit(auth={"kind": "bearer", "token": "n3w-tok"})
        # FAILS if a token-only edit takes a new secret (churn).
        self.assertEqual((row.secret_id, row.shown), (self.row.secret_id, self.row.shown))
        self.assertEqual(stored_target(row)["auth"]["token"], "n3w-tok")
        self.assertEqual(Secret.objects.count(), 1)

    def test_a_name_alone_leaves_the_secret_untouched(self) -> None:
        row = self._edit(
            name="Renamed",
            url="https://hooks.example.com/***",
            auth={"kind": "bearer", "token": "***"},
            headers={"X-Team": "***"},
        )
        self.assertEqual(row.name, "Renamed")
        # FAILS if the secret is rewritten when only the name changed.
        self.assertEqual(
            (row.secret_id, Secret.objects.get(id=row.secret_id).sealed), (self.row.secret_id, self.sealed)
        )

    def test_a_change_it_shows_takes_a_new_secret_and_drops_the_old_one(self) -> None:
        row = self._edit(url="https://other.example.com/in/T0K3N")
        self.assertNotEqual(row.secret_id, self.row.secret_id)
        self.assertEqual(row.shown["url"], "https://other.example.com/***")
        # FAILS if the replaced secret is left behind on the happy path.
        self.assertEqual(list(Secret.objects.values_list("id", flat=True)), [row.secret_id])

    def test_a_name_taken_meanwhile_leaves_the_webhook_and_no_new_secret(self) -> None:
        self.client.post("/v1/webhooks", _body(name="Other"), format="json")
        with mock.patch.object(WebhookService, "_refuse_taken_name"):
            resp = self.client.put(
                f"/v1/webhooks/{self.row.id}", _body(name="Other", url="https://new.example.com/x"), format="json"
            )
        self.assertEqual(resp.status_code, 400, resp.content)
        row = Webhook.objects.get(id=self.row.id)
        # FAILS if the target moved although the save was refused, or its new secret stays.
        self.assertEqual(
            (row.name, row.secret_id, stored_target(row)["url"]), ("Hiring alerts", self.row.secret_id, URL)
        )
        self.assertEqual(Secret.objects.count(), 2)

    def test_a_create_refused_by_the_name_constraint_drops_its_secret(self) -> None:
        with mock.patch.object(WebhookService, "_refuse_taken_name"):
            resp = self.client.post("/v1/webhooks", _body(), format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(Secret.objects.count(), 1)

    def _edit_after_a_delete(self, **fields: Any) -> None:
        stale = Webhook.objects.get(id=self.row.id)
        Webhook.objects.filter(id=self.row.id).delete()
        with self.assertRaises(WebhookGone):
            WebhookService(account_id=stale.account_id).update(stale, WebhookInput(**_body(**fields)), dry_run=False)
        # FAILS if save()'s INSERT fallback re-creates the deleted webhook.
        self.assertFalse(Webhook.objects.exists())

    def test_a_token_edit_of_a_webhook_deleted_meanwhile_is_refused(self) -> None:
        self._edit_after_a_delete(auth={"kind": "bearer", "token": "n3w-tok"})

    def test_a_switch_for_a_webhook_deleted_meanwhile_drops_its_new_secret(self) -> None:
        self._edit_after_a_delete(url="https://other.example.com/in/T0K3N")
        # Only the deleted webhook's own secret (the sweep's) is left, not the new one.
        self.assertEqual(list(Secret.objects.values_list("id", flat=True)), [self.row.secret_id])

    def test_a_rename_racing_a_new_url_is_refused_never_showing_the_old_one(self) -> None:
        original = WebhookService._build_update
        raced = []

        def read_then_raced(service: WebhookService, webhook: Webhook, data: Any) -> Any:
            built = original(service, webhook, data)
            if not raced:
                raced.append(True)
                self._edit(url="https://other.example.com/in/N3W")
            return built

        stale = Webhook.objects.get(id=self.row.id)
        data = WebhookInput.model_validate(_body(name="Renamed", url=stale.shown["url"]))
        with (
            mock.patch.object(WebhookService, "_build_update", autospec=True, side_effect=read_then_raced),
            self.assertRaises(WebhookChanged),
        ):
            WebhookService(account_id=stale.account_id).update(stale, data, dry_run=False)
        row = Webhook.objects.get(id=self.row.id)
        # FAILS (the old host shown, the new one sent to) if the row write isn't conditional.
        self.assertEqual((row.name, row.shown["url"]), ("Hiring alerts", "https://other.example.com/***"))
