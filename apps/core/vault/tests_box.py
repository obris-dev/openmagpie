"""`SecretBox`: a string sealed is ciphertext and opens to itself, a token
another key sealed is said (never guessed); and the key setting stops boot
when it's missing, a list, or not a key, saying where it goes and how to get
one."""

import os
from unittest import mock

from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings

from vault.box import SecretBox, SecretsUnreadable, env_fernet_key

OLD, NEW = Fernet.generate_key().decode(), Fernet.generate_key().decode()


class SecretBoxTests(SimpleTestCase):
    def test_a_sealed_string_is_ciphertext_and_opens_to_itself(self) -> None:
        box = SecretBox(OLD)
        token = box.seal("obw_secret")
        self.assertNotIn("obw_secret", token)
        self.assertEqual(box.open(token), "obw_secret")

    def test_a_token_another_key_sealed_or_garbage_is_said_not_guessed(self) -> None:
        for token in ("not-a-token", SecretBox(OLD).seal("k")):
            with self.subTest(token=token[:8]), self.assertRaises(SecretsUnreadable):
                SecretBox(NEW).open(token)

    @override_settings(SECRETS_ENCRYPTION_KEY=NEW)
    def test_from_settings_seals_with_the_configured_key(self) -> None:
        self.assertEqual(SecretBox(NEW).open(SecretBox.from_settings().seal("k")), "k")


class FernetKeySettingTests(SimpleTestCase):
    def _key(self, value: str | None) -> str:
        env = {} if value is None else {"SECRETS_ENCRYPTION_KEY": value}
        with mock.patch.dict(os.environ, env, clear=True):
            return env_fernet_key("SECRETS_ENCRYPTION_KEY")

    def test_the_key_is_read(self) -> None:
        self.assertEqual(self._key(f" {NEW} "), NEW)

    def test_unset_or_empty_stops_boot_saying_where_it_goes_and_how_to_get_one(self) -> None:
        for value in (None, " "):
            with self.subTest(value=value), self.assertRaises(ImproperlyConfigured) as raised:
                self._key(value)
            said = str(raised.exception)
            for words in ("apps/core/.env", "`make upgrade` adds one", "openssl rand -base64 32"):
                self.assertIn(words, said)

    def test_a_list_or_a_value_that_isnt_a_key_stops_boot(self) -> None:
        for value, words in ((f"{NEW},{OLD}", "holds one key"), ("not-a-key", "is not a Fernet key")):
            with self.subTest(value=value[:12]), self.assertRaisesRegex(ImproperlyConfigured, words):
                self._key(value)
