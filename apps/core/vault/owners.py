"""The owners of secrets in the vault: the rows that point at one (a
`Connection`, a `Webhook`, an `OpenBowerSignal`), for the sweep of secrets no owner points at any
more (`clean_orphaned_secrets`).

Each secret records its owner (`Secret.owner_kind`, `Secret.owner_id`), and
the owner records its secret (`<owner>.secret_id`). Each owner app registers
its kind and how to read, for some of its rows by their own ids, the
`secret_id` each points at now (through its own service and primary key),
from its `AppConfig.ready()`. The sweep asks a batch at a time. Rotation
doesn't need this: it works on the one table, whoever owns the rows."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from enum import StrEnum


class SecretOwnerKind(StrEnum):
    """What can own a secret (`Secret.owner_kind`): each owner app registers
    its kind here (`register_owner`)."""

    CONNECTION = "connection"
    WEBHOOK = "webhook"
    OPENBOWER_SIGNAL = "openbower_signal"


# Takes owner ids; returns a map of each owner id to the id of the secret that
# owner points at now (an owner that's gone is missing from it).
SecretIdByOwnerId = Callable[[Sequence[str]], Mapping[str, str]]

_OWNERS: dict[SecretOwnerKind, SecretIdByOwnerId] = {}


def register_owner(owner_kind: SecretOwnerKind, secret_id_by_owner_id: SecretIdByOwnerId) -> None:
    if owner_kind in _OWNERS:
        raise ValueError(f"owners of kind {owner_kind!r} are already registered")
    _OWNERS[owner_kind] = secret_id_by_owner_id


def secret_id_by_owner_id(owner_kind: str, owner_ids: Sequence[str]) -> Mapping[str, str]:
    """A map of each of these owners' ids (owners of `owner_kind`) to the id
    of the secret it points at now; an owner that's gone is missing from it.
    Raises for a kind no app registered: a sweep must never guess that a
    secret is unused."""
    try:
        read = _OWNERS[SecretOwnerKind(owner_kind)]
    except (ValueError, KeyError):
        raise LookupError(f"no owner of secrets of kind {owner_kind!r} is registered") from None
    return read(owner_ids)
