"""Connections on the wire: every read masks the secrets
(`ConnectionService.redacted_settings`), and the vault is never opened for it."""

from __future__ import annotations

from typing import Any

from openmagpie_schema.connections import ConnectionMutationResponse, ConnectionWire

from .models import Connection
from .services import ConnectionService


def _wire_fields(connection: Connection) -> dict[str, Any]:
    return {
        "id": str(connection.id) if connection.id else None,
        "kind": connection.kind,
        "settings": ConnectionService.redacted_settings(connection),
        "name": connection.name,
        "is_default": connection.is_default,
        "user_id": connection.user_id,
        "created_at": connection.created_at,
        "updated_at": connection.updated_at,
    }


def connection_wire(connection: Connection) -> ConnectionWire:
    return ConnectionWire.model_validate(_wire_fields(connection))


def connection_mutation(connection: Connection, *, dry_run: bool) -> ConnectionMutationResponse:
    return ConnectionMutationResponse.model_validate({**_wire_fields(connection), "dry_run": dry_run})
