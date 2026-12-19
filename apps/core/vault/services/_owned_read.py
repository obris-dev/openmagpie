"""How a row that holds a secret is read for use, the read side of
`SecretOwnerWrites`. An edit that changes the secret writes a new one,
switches the row to it, then drops the old one, and a delete drops the row,
then the secret: so a reader that read the row, then opens its secret, can
miss in between. `read_owned_secret` tells that race from a key that can't
open the secret by reading the row again: gone is gone, a row now pointing
at another secret is read again, and only an unchanged row is the key."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from ..box import SecretsUnreadable


class SecretOwnerGone(Exception):
    """The row that holds the secret is gone (never was, or deleted)."""


class _HoldsSecret(Protocol):
    @property
    def secret_id(self) -> str: ...


def read_owned_secret[Row: _HoldsSecret, Value](find: Callable[[], Row | None], read: Callable[[Row], Value]) -> Value:
    """`read` of the row `find` gives. `read` raises `SecretsUnreadable` when
    the vault doesn't give it the value (the secret missing, sealed under
    another key, not the shape it holds). On that, the row is read once more:
    gone raises `SecretOwnerGone`; pointing at another secret (an edit
    meanwhile) is read with that one; unchanged re-raises `SecretsUnreadable`,
    the key's fault. Any other error of `read` is the caller's."""
    row = find()
    if row is None:
        raise SecretOwnerGone()
    try:
        return read(row)
    except SecretsUnreadable:
        fresh = find()
        if fresh is None:
            raise SecretOwnerGone() from None
        if fresh.secret_id == row.secret_id:
            raise
        return read(fresh)
