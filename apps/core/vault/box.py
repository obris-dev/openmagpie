"""`SecretBox`: seals and opens one secret string at rest under one Fernet key
(`settings.SECRETS_ENCRYPTION_KEY`).

The box only knows strings: what a sealed string holds (one API key, or a
JSON object of a row's secrets) is its caller's choice. `SecretService` is
the only caller that seals or opens one, at the moment a secret is used, for
whatever holds it (a connection, a saved webhook). A token the key doesn't
open raises `SecretsUnreadable`: it was sealed under a key this server no
longer has, and the caller asks for the secret again rather than guessing.
No model import here: settings read the key through `env_fernet_key` while
they load, before the app registry is ready. Changing the key re-encrypts what's stored
(`make rotate-secrets-key`). The key itself is read here too
(`env_fernet_key`): required at boot, one key, a real Fernet one."""

from __future__ import annotations

import os

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

# `.env.example`'s SECRETS_ENCRYPTION_KEY: a real Fernet key so a copied dev
# .env boots, refused in the cloud settings (everyone has it).
EXAMPLE_FERNET_KEY = "bG9jYWwtb25seS1jaGFuZ2UtbWUtMDAwMDAwMDAwMCE="
# Works on any host (no Python packages): 32 random bytes as url-safe base64.
GENERATE_FERNET_KEY = "openssl rand -base64 32 | tr '+/' '-_'"
WHERE_THE_KEY_GOES = (
    "Add it to apps/core/.env (or the server's environment); on a self-hosted install, `make upgrade` adds one for you."
)


class SecretsUnreadable(Exception):
    """A sealed value the configured key doesn't open."""

    def __init__(self) -> None:
        super().__init__("a stored secret was sealed under a different SECRETS_ENCRYPTION_KEY; set the secret again")


class SecretBox:
    """Seals and opens secret strings under one key."""

    def __init__(self, key: str) -> None:
        self._fernet = Fernet(key)

    @classmethod
    def from_settings(cls) -> SecretBox:
        """The box for this server's `SECRETS_ENCRYPTION_KEY` (checked at boot)."""
        return cls(settings.SECRETS_ENCRYPTION_KEY)

    def seal(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode()).decode()

    def open(self, token: str) -> str:
        try:
            return self._fernet.decrypt(token.encode()).decode()
        except InvalidToken as exc:
            raise SecretsUnreadable() from exc


def env_fernet_key(name: str) -> str:
    """A required Fernet key (32 url-safe base64 bytes). Unset, empty, a list
    or a value that isn't one stops boot, saying where it goes and how to make
    one: secrets sealed under a missing key can't be read back."""
    key = os.environ.get(name, "").strip()
    if not key:
        raise ImproperlyConfigured(
            f"{name} is required: it seals account secrets at rest. {WHERE_THE_KEY_GOES} "
            f"Or generate one: {GENERATE_FERNET_KEY}"
        )
    if "," in key:
        raise ImproperlyConfigured(
            f"{name} holds one key. To change it, run `make rotate-secrets-key` (it re-encrypts what's stored)."
        )
    try:
        Fernet(key)
    except (ValueError, TypeError):
        raise ImproperlyConfigured(
            f"{name} is not a Fernet key (32 url-safe base64 bytes). Generate one: {GENERATE_FERNET_KEY}"
        ) from None
    return key
