"""The vault: a secret is sealed at rest and opened only for its account;
`rotate_secrets` re-encrypts every secret with a new key a batch at a time
(whatever holds them; a second run finishes one that stopped), names what
holds one neither key opens, and says which key the stored secrets use with
--state, changing nothing; the sweep deletes only old secrets nothing points
at, a batch at a time."""

import os
from datetime import timedelta
from io import StringIO
from unittest import mock

from cryptography.fernet import Fernet
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from vault.box import SecretBox, SecretsUnreadable
from vault.models import Secret
from vault.owners import SecretOwnerKind
from vault.services import SecretService

CONNECTION, WEBHOOK = SecretOwnerKind.CONNECTION, SecretOwnerKind.WEBHOOK

OLD, NEW = Fernet.generate_key().decode(), Fernet.generate_key().decode()
ACCOUNT = "01ACCOUNT0000000000000000A"


@override_settings(SECRETS_ENCRYPTION_KEY=OLD)
class SecretServiceTests(TestCase):
    def test_a_secret_is_sealed_at_rest_and_opens_only_for_its_account(self) -> None:
        vault = SecretService(account_id=ACCOUNT)
        secret_id = vault.create("obw_live", user_id="u", owner_kind=CONNECTION, owner_id="01CONN")
        row = Secret.objects.get(id=secret_id)
        self.assertNotIn("obw_live", row.sealed)
        self.assertEqual((row.owner_kind, row.owner_id), ("connection", "01CONN"))
        self.assertEqual(vault.open(secret_id, owner_kind=CONNECTION, owner_id="01CONN"), "obw_live")
        # FAILS if another account's service can open it.
        with self.assertRaises(Secret.DoesNotExist):
            SecretService(account_id="01OTHER00000000000000000AA").open(
                secret_id, owner_kind=CONNECTION, owner_id="01CONN"
            )
        # FAILS if another holder in the same account can open it (a bad pointer).
        for kind, owner_id in ((CONNECTION, "01OTHERCONN"), (WEBHOOK, "01CONN")):
            with self.subTest(kind=kind, owner_id=owner_id), self.assertRaises(Secret.DoesNotExist):
                vault.open(secret_id, owner_kind=kind, owner_id=owner_id)
            with self.subTest(kind=kind, owner_id=owner_id), self.assertRaises(Secret.DoesNotExist):
                vault.replace(secret_id, "x", owner_kind=kind, owner_id=owner_id)

    def test_replace_changes_it_in_place_and_never_brings_one_back(self) -> None:
        vault = SecretService(account_id=ACCOUNT)
        owner = {"owner_kind": WEBHOOK, "owner_id": "01HOOK"}
        secret_id = vault.create("old", user_id="u", **owner)
        vault.replace(secret_id, "new", **owner)
        self.assertEqual((vault.open(secret_id, **owner), Secret.objects.count()), ("new", 1))
        vault.discard(secret_id)
        # FAILS (a secret re-created) if replace saves a row that's gone.
        with self.assertRaises(Secret.DoesNotExist):
            vault.replace(secret_id, "again", **owner)
        self.assertFalse(Secret.objects.exists())

    def test_discard_is_scoped_and_quiet(self) -> None:
        secret_id = SecretService(account_id=ACCOUNT).create("x", user_id="u", owner_kind=WEBHOOK, owner_id="01H")
        SecretService(account_id="01OTHER00000000000000000AA").discard(secret_id)
        self.assertTrue(Secret.objects.filter(id=secret_id).exists())
        SecretService(account_id=ACCOUNT).discard(secret_id)
        SecretService(account_id=ACCOUNT).discard(secret_id)  # already gone: no error
        self.assertFalse(Secret.objects.exists())

    def test_a_secret_sealed_under_another_key_says_so(self) -> None:
        secret = Secret.objects.create(
            user_id="u", account_id=ACCOUNT, owner_kind="connection", owner_id="01C", sealed=SecretBox(NEW).seal("x")
        )
        with self.assertRaises(SecretsUnreadable):
            SecretService(account_id=ACCOUNT).open(str(secret.id), owner_kind=CONNECTION, owner_id="01C")


@override_settings(SECRETS_ENCRYPTION_KEY=OLD)
class RotateSecretsTests(TestCase):
    def _secret(self, sealed: str, owner_kind: str = "connection", owner_id: str = "01OWNER") -> Secret:
        return Secret.objects.create(
            user_id="u", account_id=ACCOUNT, owner_kind=owner_kind, owner_id=owner_id, sealed=sealed
        )

    def _run(self, new_key: str, *args: str) -> str:
        out = StringIO()
        with mock.patch.dict(os.environ, {"SECRETS_NEW_ENCRYPTION_KEY": new_key}):
            call_command("rotate_secrets", *args, stdout=out)
        return out.getvalue()

    def test_every_secret_is_reencrypted_whatever_holds_it(self) -> None:
        held = [self._secret(SecretBox(OLD).seal(v), kind) for v, kind in (("k1", "connection"), ("t1", "webhook"))]
        said = self._run(NEW)
        self.assertIn("Re-encrypted 2 secret(s)", said)
        for secret, value in zip(held, ("k1", "t1"), strict=True):
            secret.refresh_from_db()
            # FAILS if a secret still needs the old key.
            self.assertEqual(SecretBox(NEW).open(secret.sealed), value)

    def test_one_the_current_key_cant_open_is_named_by_what_holds_it_and_left(self) -> None:
        stranded = self._secret(SecretBox(Fernet.generate_key().decode()).seal("x"), "webhook", "01HOOKID")
        before = stranded.sealed
        said = self._run(NEW)
        self.assertIn("The webhook 01HOOKID secret was already unreadable", said)
        stranded.refresh_from_db()
        self.assertEqual(stranded.sealed, before)

    def test_it_goes_a_batch_at_a_time_and_a_second_run_finishes_a_stopped_one(self) -> None:
        secrets = [self._secret(SecretBox(OLD).seal(value)) for value in ("k1", "k2", "k3")]
        sealed = SecretBox.seal
        calls = {"n": 0}

        def fail_second(box: SecretBox, plaintext: str) -> str:
            calls["n"] += 1
            if calls["n"] == 2:
                raise RuntimeError("stopped")
            return sealed(box, plaintext)

        with mock.patch.object(SecretBox, "seal", fail_second), self.assertRaises(RuntimeError):
            SecretService.Global.reencrypt_all(SecretBox(NEW), batch_size=1)
        opened_by_new = [_opens_with(NEW, s) for s in secrets]
        # FAILS if it's one transaction (nothing kept) or doesn't commit per batch.
        self.assertEqual(opened_by_new.count(True), 1)
        done = SecretService.Global.reencrypt_all(SecretBox(NEW), batch_size=2)
        # The second run finishes: the one already moved counts as done, not unreadable.
        self.assertEqual((done.resealed, done.already_new, done.unreadable), (2, 1, []))
        self.assertTrue(all(_opens_with(NEW, s) for s in secrets))

    def test_state_says_which_key_the_stored_secrets_use_and_changes_nothing(self) -> None:
        def state() -> str:
            return self._run(NEW, "--state").strip()

        self.assertEqual(state(), "none")
        secret = self._secret(SecretBox(OLD).seal("k1"))
        self.assertEqual(state(), "current")
        secret.refresh_from_db()
        # FAILS if --state re-encrypts: the secret must still open with the current key only.
        self.assertEqual(SecretBox(OLD).open(secret.sealed), "k1")
        # A rotation that committed before it was cut off.
        Secret.objects.filter(id=secret.id).update(sealed=SecretBox(NEW).seal("k1"))
        self.assertEqual(state(), "new")
        self._secret(SecretBox(OLD).seal("k2"))
        self.assertEqual(state(), "mixed")

    def test_no_new_key_or_the_same_key_is_refused(self) -> None:
        for value, words in (("", "Set SECRETS_NEW_ENCRYPTION_KEY"), (OLD, "is the current key")):
            with self.subTest(value=value[:6]), self.assertRaisesRegex(CommandError, words):
                self._run(value)


@override_settings(SECRETS_ENCRYPTION_KEY=OLD)
class DiscardOrphansTests(TestCase):
    def test_sweeps_only_old_secrets_nothing_points_at(self) -> None:
        from integrations.testing import stored_connection

        held = stored_connection(account_id=ACCOUNT, settings={"server_url": "https://o.example.com"}, secrets={})
        orphan = SecretService(account_id=ACCOUNT).create(
            "left over", user_id="u", owner_kind=CONNECTION, owner_id="01GONE"
        )
        # Now, both are younger than the grace period: a save may still be in flight.
        self.assertEqual(SecretService.Global.discard_orphans(), 0)
        # A day on, the one nothing points at goes; the connection's stays.
        self.assertEqual(SecretService.Global.discard_orphans(now=timezone.now() + timedelta(days=1)), 1)
        self.assertEqual(list(Secret.objects.values_list("id", flat=True)), [held.secret_id])
        self.assertFalse(Secret.objects.filter(id=orphan).exists())

    def test_a_kind_nothing_registered_is_refused_not_guessed_once_the_rest_is_swept(self) -> None:
        secret = Secret.objects.create(
            user_id="u", account_id=ACCOUNT, owner_kind="plugin_thing", owner_id="01X", sealed="x"
        )
        orphan = SecretService(account_id=ACCOUNT).create(
            "left over", user_id="u", owner_kind=CONNECTION, owner_id="01GONE"
        )
        with self.assertRaisesRegex(LookupError, "plugin_thing"):
            SecretService.Global.discard_orphans(now=timezone.now() + timedelta(days=1))
        self.assertTrue(Secret.objects.filter(id=secret.id).exists())
        # FAILS if one unknown kind stops every other secret being swept.
        self.assertFalse(Secret.objects.filter(id=orphan).exists())

    def test_the_sweep_goes_a_batch_at_a_time(self) -> None:
        vault = SecretService(account_id=ACCOUNT)
        for n in range(3):
            vault.create("left over", user_id="u", owner_kind=CONNECTION, owner_id=f"01GONE{n}")
        with mock.patch("vault.services._service.VAULT_BATCH", 2):
            self.assertEqual(SecretService.Global.discard_orphans(now=timezone.now() + timedelta(days=1)), 3)
        self.assertFalse(Secret.objects.exists())

    def test_the_command_runs_the_sweep(self) -> None:
        out = StringIO()
        call_command("clean_orphaned_secrets", stdout=out)
        self.assertIn("Deleted 0 orphaned secret(s).", out.getvalue())


def _opens_with(key: str, secret: Secret) -> bool:
    secret.refresh_from_db()
    try:
        SecretBox(key).open(secret.sealed)
    except SecretsUnreadable:
        return False
    return True
