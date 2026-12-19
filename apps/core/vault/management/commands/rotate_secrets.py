"""Re-encrypt every stored secret (the `vault` table: connections' API keys,
saved webhooks' targets, saved signals' webhook URLs) with a new key: each opened with this server's
SECRETS_ENCRYPTION_KEY and sealed with the key in SECRETS_NEW_ENCRYPTION_KEY,
a batch at a time (each committed). Safe to run again with the same new key
after a stop partway: a secret it already opens counts as done, so the second
run finishes the first. The new key is read from the environment, never an
argument.

Self-hosted: `make rotate-secrets-key` does it all (generates the new key,
stops core, runs this, writes the key into apps/core/.env, starts core). A
deploy managed outside make (DJANGO_ENV=cloud): set SECRETS_NEW_ENCRYPTION_KEY,
stop core and every job runner, run this, then make the new key
SECRETS_ENCRYPTION_KEY, drop the NEW variable and start core. A secret the current key doesn't open is named by what holds it (a
connection, a webhook, a saved signal): it was already unreadable, and is entered again there.

`--state` changes nothing: it prints which key the stored secrets use, so a
rotation cut off partway can be finished (`make rotate-secrets-key` does this
itself): `new` (the new key opens them all: done), `current` (none moved
yet), `mixed` (it stopped partway: run again to finish), or `none` (nothing
either key opens, so either will do)."""

from __future__ import annotations

import os
from enum import StrEnum

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.management.base import BaseCommand, CommandError

from vault.box import SecretBox, env_fernet_key
from vault.services import SecretService

NEW_KEY_ENV = "SECRETS_NEW_ENCRYPTION_KEY"


class RotationState(StrEnum):
    """Which key the stored secrets use (`--state`); `mixed` is a run that
    stopped partway, finished by running again."""

    NEW = "new"
    CURRENT = "current"
    NONE = "none"
    MIXED = "mixed"


class Command(BaseCommand):
    help = f"Re-encrypt every stored secret with the key in ${NEW_KEY_ENV}."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--state",
            action="store_true",
            help="Change nothing; print which key the stored secrets use: new, current, none or mixed.",
        )

    def handle(self, *args, **options) -> None:
        if not os.environ.get(NEW_KEY_ENV, "").strip():
            raise CommandError(f"Set {NEW_KEY_ENV} to the new key (`make rotate-secrets-key` does it for you).")
        try:
            new_key = env_fernet_key(NEW_KEY_ENV)
        except ImproperlyConfigured as exc:
            raise CommandError(str(exc)) from exc
        if new_key == settings.SECRETS_ENCRYPTION_KEY:
            raise CommandError(f"{NEW_KEY_ENV} is the current key; give a new one.")
        if options["state"]:
            self.stdout.write(_state(SecretBox(new_key)).value)
            return
        done = SecretService.Global.reencrypt_all(SecretBox(new_key))
        self.stdout.write(f"Re-encrypted {done.resealed} secret(s) with the new key.")
        if done.already_new:
            self.stdout.write(f"{done.already_new} already used it (a run that stopped partway).")
        for owner in done.unreadable:
            self.stdout.write(
                f"The {owner} secret was already unreadable (sealed under an older key): enter it again there."
            )


def _state(new_box: SecretBox) -> RotationState:
    by_current, by_new = SecretService.Global.opened_by(SecretBox.from_settings(), new_box)
    if by_current and by_new:
        return RotationState.MIXED
    if by_new:
        return RotationState.NEW
    if by_current:
        return RotationState.CURRENT
    return RotationState.NONE
