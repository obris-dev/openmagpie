"""Saved signals on the wire: every read shows the webhook URL masked
(`scheme://host/***`, from the row's `origin`), so no response carries a
signal's token and no read opens the vault."""

from __future__ import annotations

from typing import Any

from openmagpie_schema.masking import redact_url
from openmagpie_schema.openbower import OpenBowerSignalMutationResponse, OpenBowerSignalWire

from ..models import OpenBowerSignal


def _wire_fields(signal: OpenBowerSignal) -> dict[str, Any]:
    return {
        "id": str(signal.id) if signal.id else None,
        "name": signal.name,
        # Empty only on a create's dry run: nothing is made in OpenBower yet.
        "external_id": signal.external_id or None,
        "webhook_url": redact_url(signal.origin) if signal.origin else None,
        "columns": signal.columns,
        "user_id": signal.user_id,
        "created_at": signal.created_at,
    }


def signal_wire(signal: OpenBowerSignal) -> OpenBowerSignalWire:
    return OpenBowerSignalWire.model_validate(_wire_fields(signal))


def signal_mutation(signal: OpenBowerSignal, *, dry_run: bool) -> OpenBowerSignalMutationResponse:
    return OpenBowerSignalMutationResponse.model_validate({**_wire_fields(signal), "dry_run": dry_run})
