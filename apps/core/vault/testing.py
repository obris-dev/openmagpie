"""Test helpers other apps' tests import: a secret's sealed text replaced as
is (a token from another key, say), with no sealing of its own."""

from __future__ import annotations

from .models import Secret


def reseal_as_is(secret_id: str, sealed: str) -> None:
    Secret.objects.filter(id=secret_id).update(sealed=sealed)
