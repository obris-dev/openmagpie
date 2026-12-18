"""Test helpers: a connection written as stored (its secrets in the vault),
bypassing the service's checks."""

from __future__ import annotations

import json
from typing import Any

import ulid

from vault.services import SecretService

from .models import Connection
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
