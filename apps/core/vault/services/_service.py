"""An account's secrets: the one place a `Secret` is created, replaced,
opened or discarded, each held to the account. What a sealed string holds
(one API key, a JSON object of a row's secrets) is its owner's choice.

The vault is written as if it were its own store, never in one transaction
with an owner's row: an owner writes its secret first and then the row
pointing at it, and drops a secret only once nothing points at it. A failure
between the two can leave a secret nothing points at (swept later,
`Global.discard_orphans`), never a row pointing at a missing or wrong one.
A dry run writes nothing here.

`Global` is the key change across accounts (`rotate_secrets`, one table, so
a new kind of owner needs nothing for it) and the sweep."""

from __future__ import annotations

import builtins
import logging
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from itertools import batched
from typing import NamedTuple

from django.db import DatabaseError, transaction
from django.db.models import QuerySet
from django.utils import timezone

from common.db import ID_IN_CHUNK
from common.fields import min_ulid_at
from vault.box import SecretBox, SecretsUnreadable

from .. import owners
from ..models import Secret
from ..owners import SecretOwnerKind

logger = logging.getLogger("vault")

# A secret nothing points at is swept only once it's this old: an owner
# writes its secret before the row that points at it, so a young one may be
# a save still in flight.
ORPHAN_GRACE = timedelta(hours=1)
# Rows per batch when rotation or the sweep walks the table: memory and the
# rows locked at once stay at this many, whatever the table's size (and the
# sweep's id lists within `ID_IN_CHUNK`).
VAULT_BATCH = 500
assert VAULT_BATCH <= ID_IN_CHUNK


@dataclass
class Rotation:
    """What a rotation run did: secrets re-sealed, ones the new key already
    opened (a run before it stopped partway), and the owner (`<kind> <id>`)
    of each one neither key opens."""

    resealed: int = 0
    already_new: int = 0
    unreadable: builtins.list[str] = field(default_factory=builtins.list)


class SecretService:
    """Secrets of one account."""

    class Global:
        """Across accounts: `rotate_secrets`' re-encryption and the sweep.
        Each walks the table a batch at a time (by id, the primary key), so
        memory and locks stay at one batch whatever the table's size."""

        @staticmethod
        def reencrypt_all(new_box: SecretBox, *, batch_size: int = VAULT_BATCH) -> Rotation:
            """Every secret this server's key opens sealed with `new_box`, a
            batch at a time: each batch's rows locked, re-sealed and committed
            together. Safe to run again after a stop partway: a secret the new
            key already opens counts as done, so a second run finishes what
            the first began. Run with core stopped (`make rotate-secrets-key`),
            so no save under the old key lands meanwhile; `.env` switches keys
            only once a run has finished. A secret neither key opens is named
            by its owner (`<kind> <id>`), left as is, and entered again
            there."""
            current = SecretBox.from_settings()
            result = Rotation()
            last = ""
            while True:
                with transaction.atomic():
                    batch = list(
                        Secret.objects.select_for_update()
                        .filter(id__gt=last)
                        .order_by("id")
                        .only("id", "sealed", "owner_kind", "owner_id")[:batch_size]
                    )
                    if not batch:
                        return result
                    changed = [secret for secret in batch if _resealed(secret, current, new_box, result)]
                    Secret.objects.bulk_update(changed, ["sealed"])
                last = str(batch[-1].id)

        @staticmethod
        def opened_by(current: SecretBox, new: SecretBox) -> tuple[int, int]:
            """How many secrets each key opens, changing nothing: which key
            the stored secrets use, for a rotation cut off partway
            (`rotate_secrets --state`). Streamed, never the whole table in
            memory."""
            by_current = by_new = 0
            for sealed in Secret.objects.values_list("sealed", flat=True).iterator(chunk_size=VAULT_BATCH):
                by_current += _opens(current, sealed)
                by_new += _opens(new, sealed)
            return by_current, by_new

        @staticmethod
        def discard_orphans(*, now: datetime | None = None) -> int:
            """Delete the secrets nothing points at any more (a save or a
            delete that failed partway), only once older than `ORPHAN_GRACE`.
            A batch at a time: each one's owners asked, by their own ids,
            which secret they point at now (`vault.owners`); one whose owner
            is gone or points elsewhere goes. Raises for a kind no app
            registered, once every other batch is swept. Returns how many
            went."""
            cutoff = (now if now is not None else timezone.now()) - ORPHAN_GRACE
            # A ULID starts with its time, so "older than the cutoff" rides the
            # primary key (no index on created_at needed).
            old = Secret.objects.filter(id__lt=min_ulid_at(cutoff)).values_list("id", "owner_kind", "owner_id")
            deleted = 0
            unknown: set[str] = set()
            for rows in batched(old.iterator(chunk_size=VAULT_BATCH), VAULT_BATCH, strict=False):
                orphans = _orphans_in([_StoredSecret(str(row[0]), str(row[1]), str(row[2])) for row in rows], unknown)
                if orphans:
                    deleted += Secret.objects.filter(id__in=orphans).delete()[0]
            if unknown:
                raise LookupError(f"no owner of secrets of kind(s) {', '.join(sorted(unknown))} is registered")
            return deleted

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("SecretService needs an account_id")
        self.account_id = account_id

    def create(self, value: str, *, user_id: str, owner_kind: SecretOwnerKind, owner_id: str) -> str:
        """`value` sealed and saved as a new secret for its owner. Returns its
        id, for the owner's row to point at (saved after this)."""
        secret = Secret(
            user_id=user_id,
            account_id=self.account_id,
            owner_kind=owner_kind,
            owner_id=owner_id,
            sealed=SecretBox.from_settings().seal(value),
        )
        secret.save(force_insert=True)
        return str(secret.id)

    def replace(self, secret_id: str, value: str, *, owner_kind: SecretOwnerKind, owner_id: str) -> None:
        """The secret holding `value` now, in place: for an edit that changes
        only the secret, so the row pointing at it stays as it is. Raises
        `Secret.DoesNotExist` when it's gone or isn't this owner's (never
        brings one back)."""
        sealed = SecretBox.from_settings().seal(value)
        updated = self._owned(secret_id, owner_kind, owner_id).update(sealed=sealed, updated_at=timezone.now())
        if not updated:
            raise Secret.DoesNotExist(f"no secret {secret_id}")

    def open(self, secret_id: str, *, owner_kind: SecretOwnerKind, owner_id: str) -> str:
        """What the secret holds, for the moment it's used. Raises
        `SecretsUnreadable` when the key that sealed it is gone (its owner
        asks for it again), and `Secret.DoesNotExist` when it isn't this
        account's, or this owner's."""
        return SecretBox.from_settings().open(self._owned(secret_id, owner_kind, owner_id).get().sealed)

    def _owned(self, secret_id: str, owner_kind: SecretOwnerKind, owner_id: str) -> QuerySet[Secret]:
        """The secret, held to this account and to the owner it records, so a
        holder can only reach its own."""
        return Secret.objects.filter(id=secret_id, account_id=self.account_id, owner_kind=owner_kind, owner_id=owner_id)

    def discard(self, secret_id: str) -> None:
        """Delete a secret nothing points at any more (a replaced one, a
        deleted owner's, a failed create's). Best effort: a failure is logged
        and left to the sweep, never raised over the owner's own write."""
        if not secret_id:
            return
        try:
            with transaction.atomic():
                Secret.objects.filter(id=secret_id, account_id=self.account_id).delete()
        except DatabaseError:
            logger.warning("secret %s: not discarded (left to the sweep)", secret_id, exc_info=True)


def _resealed(secret: Secret, current: SecretBox, new_box: SecretBox, result: Rotation) -> bool:
    """`secret` sealed with `new_box` when the current key opens it (True:
    write it); otherwise counted as already new, or as unreadable."""
    try:
        plaintext = current.open(secret.sealed)
    except SecretsUnreadable:
        if _opens(new_box, secret.sealed):
            result.already_new += 1
        else:
            result.unreadable.append(f"{secret.owner_kind} {secret.owner_id}")
        return False
    secret.sealed = new_box.seal(plaintext)
    result.resealed += 1
    return True


class _StoredSecret(NamedTuple):
    """A secret as the sweep reads it: its own id, and the owner it records
    (`owner_kind` + `owner_id`, the id of the `Connection` / `Webhook` row)."""

    secret_id: str
    owner_kind: str
    owner_id: str


def _orphans_in(secrets: Iterable[_StoredSecret], unknown: set[str]) -> builtins.list[str]:
    """The ids of the secrets whose owner is gone, or now points at a
    different secret (an edit switched it). Each kind of owner is asked once
    per batch; a kind no app registered is added to `unknown` and its
    secrets kept."""
    by_kind: defaultdict[str, builtins.list[_StoredSecret]] = defaultdict(builtins.list)
    for secret in secrets:
        by_kind[secret.owner_kind].append(secret)
    orphans: builtins.list[str] = []
    for owner_kind, of_kind in by_kind.items():
        # owner id -> the secret id that owner points at now (gone: missing)
        try:
            secret_id_by_owner = owners.secret_id_by_owner_id(owner_kind, [secret.owner_id for secret in of_kind])
        except LookupError:
            unknown.add(owner_kind)
            continue
        orphans += [
            secret.secret_id for secret in of_kind if secret_id_by_owner.get(secret.owner_id) != secret.secret_id
        ]
    return orphans


def _opens(box: SecretBox, sealed: str) -> bool:
    try:
        box.open(sealed)
    except SecretsUnreadable:
        return False
    return True
