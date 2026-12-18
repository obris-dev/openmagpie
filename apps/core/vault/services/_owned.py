"""How a row that holds a secret (`secret_id`) and the secret are written,
the vault as its own store, never one transaction with the row. The one
copy every owner (a connection, a saved webhook) uses:

- create: the secret, then the row pointing at it; a refused insert drops
  the secret.
- edit: only what changed. The row alone; the secret alone, in place (the
  row claimed first); or both, as a new secret the row switches to, the old
  one then dropped. Every row write is conditional on the row as the edit
  read it (its `secret_id` and `updated_at`), so of two edits racing, the
  second is refused (`changed`), never merged over the first; a deleted row
  is refused (`gone`), never brought back.
- delete: the row, then the secret once the delete commits.

A failure can leave a secret nothing points at (swept,
`SecretService.Global.discard_orphans`), never a row pointing at a missing
or wrong one."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import ulid
from django.db import IntegrityError, models, transaction
from django.utils import timezone

from ..models import Secret
from ..owners import SecretOwnerKind
from ._service import SecretService


@dataclass(frozen=True)
class SecretOwner:
    """What an owner app tells the writes about its rows: their manager
    (rows with `id`, `account_id`, `user_id`, `secret_id`, `updated_at`), its kind as the
    vault records it, and the errors it answers with: the row deleted
    meanwhile (`gone`, a 404), changed by another edit since it was read
    (`changed`, a 409), or a unique key taken meanwhile (`taken`, the same
    refusal as the owner's own check)."""

    objects: models.Manager[Any]
    kind: SecretOwnerKind
    gone: Callable[[str], Exception]
    changed: Callable[[str], Exception]
    taken: Callable[[Any], Exception]


class SecretOwnerWrites:
    """The writes for one owner kind, in one account."""

    def __init__(self, owner: SecretOwner, vault: SecretService) -> None:
        self.owner = owner
        self.vault = vault

    def create(self, row: Any, value: str) -> None:
        """`value` sealed as the new row's secret, then the row inserted
        pointing at it (`force_insert`: a create never updates). Raises
        `taken` when the insert is refused, its secret dropped."""
        row.id = str(ulid.ulid())  # the secret records what holds it
        row.secret_id = self._seal(row, value)
        try:
            with transaction.atomic():
                row.save(force_insert=True)
        except IntegrityError as exc:
            self.vault.discard(row.secret_id)
            raise self.owner.taken(row) from exc

    def update(self, row: Any, *, value: str | None, fields: dict[str, Any]) -> None:
        """Write what changed since `row` was read: `value` the secret's new
        content (None: unchanged), `fields` the row's changed columns. Both
        -> a new secret the row switches to; the secret alone -> replaced in
        place; the row alone -> the row. Raises `changed` when another edit
        wrote the row since it was read, `gone` when it was deleted."""
        if value is None:
            if fields and (refused := self._write_row(row, **fields)):
                raise refused
            return
        if fields:
            self._switch(row, value, fields)
            return
        # The row claimed first (its updated_at, conditional on the read), so
        # an edit that read it before is refused; nothing on it changes, so a
        # failed replace after leaves no mismatch.
        if refused := self._write_row(row):
            raise refused
        try:
            self.vault.replace(row.secret_id, value, owner_kind=self.owner.kind, owner_id=str(row.id))
        except Secret.DoesNotExist as exc:
            raise self._lost(row) from exc

    def delete(self, row: Any) -> None:
        """The row, then its secret once the delete commits (a caller's lock
        and checks share its transaction)."""
        self._rows().filter(id=row.id).delete()
        secret_id = row.secret_id
        transaction.on_commit(lambda: self.vault.discard(secret_id))

    def _switch(self, row: Any, value: str, fields: dict[str, Any]) -> None:
        previous = row.secret_id
        new = self._seal(row, value)
        if refused := self._write_row(row, **fields, secret_id=new):
            self.vault.discard(new)
            raise refused
        self.vault.discard(previous)

    def _write_row(self, row: Any, **fields: Any) -> Exception | None:
        """`fields` written to the row only if it's as the edit read it (the
        same secret, not updated since), and the row updated in memory too;
        or the refusal when it isn't, for the caller to raise."""
        now = timezone.now()
        try:
            with transaction.atomic():
                updated = (
                    self._rows()
                    .filter(id=row.id, secret_id=row.secret_id, updated_at=row.updated_at)
                    .update(**fields, updated_at=now)
                )
        except IntegrityError:
            return self.owner.taken(row)
        if not updated:
            return self._lost(row)
        for name, value in {**fields, "updated_at": now}.items():
            setattr(row, name, value)
        return None

    def _lost(self, row: Any) -> Exception:
        """Why a conditional write found no row: deleted, or changed."""
        if self._rows().filter(id=row.id).exists():
            return self.owner.changed(str(row.id))
        return self.owner.gone(str(row.id))

    def _rows(self) -> models.QuerySet:
        return self.owner.objects.filter(account_id=self.vault.account_id)

    def _seal(self, row: Any, value: str) -> str:
        return self.vault.create(value, user_id=row.user_id, owner_kind=self.owner.kind, owner_id=str(row.id))
