"""Test helpers: a connection, or a saved OpenBower signal, written as stored
(its secrets in the vault), bypassing the service's checks and OpenBower."""

from __future__ import annotations

import json
from typing import Any

import ulid

from vault.services import SecretService

from .models import Connection, OpenBowerSignal
from .openbower.services.signals import SECRET_OWNER_KIND as SIGNAL_OWNER_KIND
from .openbower.services.signals import origin_of, signal_secret
from .services import SECRET_OWNER_KIND


def stored_connection(
    *, account_id: str, settings: dict[str, Any], secrets: dict[str, str], kind: str = "openbower", user_id: str = "u"
) -> Connection:
    connection = Connection(id=str(ulid.ulid()), user_id=user_id, account_id=account_id, kind=kind, settings=settings)
    connection.secret_id = SecretService(account_id=account_id).create(
        json.dumps(secrets), user_id=user_id, owner_kind=SECRET_OWNER_KIND, owner_id=str(connection.id)
    )
    connection.save(force_insert=True)
    return connection


def stored_signal(
    *, account_id: str, name: str, url: str, columns: list[dict[str, Any]] | None = None, user_id: str = "u"
) -> OpenBowerSignal:
    """A saved signal sending to `url`, its columns as OpenBower lists them
    (`{"key", "label", "type"}`)."""
    signal = OpenBowerSignal(
        id=str(ulid.ulid()),
        user_id=user_id,
        account_id=account_id,
        name=name,
        external_id=str(ulid.ulid()),
        origin=origin_of(url),
        columns=columns or [],
    )
    signal.secret_id = SecretService(account_id=account_id).create(
        signal_secret(url), user_id=user_id, owner_kind=SIGNAL_OWNER_KIND, owner_id=str(signal.id)
    )
    signal.save(force_insert=True)
    return signal
