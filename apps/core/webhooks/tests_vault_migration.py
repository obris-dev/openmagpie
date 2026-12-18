"""Migration 0002, run for real: a saved webhook written the old way (its
target on the row) moves into the vault (sealed, recording its owner) and
`shown` keeps what a read shows, its sign-in masked even on a row today's
checks refuse; undone, the target comes back to the row and its secret goes (and a missing
secret stops the undo, naming the webhook).
And its frozen masking matches the app's (`shown_of`), so a later change to
the app's masking shows up here."""

import importlib
import json

import ulid
from cryptography.fernet import Fernet
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import SimpleTestCase, TransactionTestCase, override_settings

from vault.box import SecretBox
from webhooks.services import shown_of, typed_target

_MIGRATION = importlib.import_module("webhooks.migrations.0002_target_in_vault")

KEY = Fernet.generate_key().decode()
BEFORE = [("webhooks", "0001_initial"), ("vault", "0001_initial")]
AFTER = [("webhooks", "0002_target_in_vault")]
TARGET = {
    "url": "https://hooks.example.com/T0/secret-path",
    "method": "PUT",
    "headers": {"X-Team": "hiring"},
    "auth": {"kind": "bearer", "token": "s3cret-tok"},
}
# Saved before a check got stricter (a header value it now refuses), with a
# sign-in that's still fine.
REFUSED = {
    "url": "https://hooks.example.com/T1/other",
    "method": "POST",
    "headers": {"X-Team": "caf\u00e9"},
    "auth": {"kind": "bearer", "token": "s3cret-two"},
}


def _migrate(targets):
    """The schema moved to `targets`; the models as of there."""
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    executor.loader.build_graph()
    return executor.loader.project_state(targets).apps


@override_settings(SECRETS_ENCRYPTION_KEY=KEY)
class TargetIntoVaultTests(TransactionTestCase):
    def tearDown(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_a_target_moves_into_the_vault_and_back(self) -> None:
        old = _migrate(BEFORE)
        webhook_id, refused_id = str(ulid.ulid()), str(ulid.ulid())
        old_webhook = old.get_model("webhooks", "Webhook")
        old_webhook.objects.create(id=webhook_id, user_id="u", account_id="01ACCT", name="Hiring", target=TARGET)
        old_webhook.objects.create(id=refused_id, user_id="u", account_id="01ACCT", name="Old", target=REFUSED)

        new = _migrate(AFTER)
        webhook = new.get_model("webhooks", "Webhook").objects.get(id=webhook_id)
        secret = new.get_model("vault", "Secret").objects.get(id=webhook.secret_id)
        self.assertEqual((secret.account_id, secret.owner_kind, secret.owner_id), ("01ACCT", "webhook", webhook_id))
        # FAILS if the target stays in the clear, or isn't the whole target.
        self.assertNotIn("s3cret", secret.sealed)
        self.assertEqual(json.loads(SecretBox(KEY).open(secret.sealed)), TARGET)
        self.assertEqual(
            webhook.shown,
            {
                "method": "PUT",
                "url": "https://hooks.example.com/***",
                "headers": {"X-Team": "***"},
                "auth": {"kind": "bearer", "token": "***"},
            },
        )

        refused = new.get_model("webhooks", "Webhook").objects.get(id=refused_id)
        # FAILS (auth: None, and a CLI edit seeded from it would clear the sign-in) if it's dropped.
        self.assertEqual(refused.shown["auth"], {"kind": "bearer", "token": "***"})
        self.assertEqual(refused.shown["headers"], {"X-Team": "***"})
        refused_secret = new.get_model("vault", "Secret").objects.get(id=refused.secret_id)
        self.assertEqual(json.loads(SecretBox(KEY).open(refused_secret.sealed)), REFUSED)

        undone = _migrate(BEFORE)
        self.assertEqual(undone.get_model("webhooks", "Webhook").objects.get(id=webhook_id).target, TARGET)
        self.assertEqual(undone.get_model("webhooks", "Webhook").objects.get(id=refused_id).target, REFUSED)
        self.assertFalse(undone.get_model("vault", "Secret").objects.exists())

    def test_undoing_it_with_a_secret_missing_stops_naming_the_webhook(self) -> None:
        old = _migrate(BEFORE)
        webhook_id = str(ulid.ulid())
        old.get_model("webhooks", "Webhook").objects.create(
            id=webhook_id, user_id="u", account_id="01ACCT", name="Hiring", target=TARGET
        )
        new = _migrate(AFTER)
        new.get_model("vault", "Secret").objects.all().delete()
        # FAILS (the webhook's target silently undone to {}) if a missing secret isn't refused.
        with self.assertRaisesRegex(RuntimeError, webhook_id):
            _migrate(BEFORE)


class FrozenMaskingTests(SimpleTestCase):
    """The migration's own copy of the masking equals the app's, for valid
    targets of every sign-in kind and for the edge cases redact_url handles.
    If this fails after a change to the app's masking, existing rows' `shown`
    needs refreshing too (an edit keeps a masked URL only when it's sent back
    exactly as shown)."""

    def test_the_migrations_masking_is_the_apps(self) -> None:
        targets = [
            TARGET,
            {"url": "https://h.example.com:8443/p?q=1", "method": "PATCH", "headers": {}, "auth": None},
            {"url": "http://[2001:db8::1]:8080/x", "method": "POST", "headers": {"A": "b", "C": "d"}},
            {"url": "https://h.example.com/x", "auth": {"kind": "basic", "username": "me", "password": "pw"}},
            {"url": "https://h.example.com/x", "auth": {"kind": "api_key", "header": "X-Key", "key": "k"}},
            {"url": "https://h.example.com/x", "method": "PUT"},
            {"url": "not a url", "method": "GET", "headers": {"X-Team": "caf\u00e9"}},
            {"url": "https://h.example.com:99999/x"},
        ]
        for raw in targets:
            with self.subTest(raw=raw):
                self.assertEqual(_MIGRATION._shown(raw), shown_of(typed_target(raw, webhook_id="w")))

    def test_a_sign_in_on_a_row_todays_checks_refuse_is_kept_as_the_app_keeps_it(self) -> None:
        self.assertEqual(_MIGRATION._shown(REFUSED)["auth"], shown_of(typed_target(REFUSED, webhook_id="w"))["auth"])
