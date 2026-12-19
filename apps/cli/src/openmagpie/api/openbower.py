"""Saved OpenBower signals API resource client: `/v1/openbower/signals`.
The request and response models live once in the shared
`openmagpie_schema.openbower`."""

from __future__ import annotations

from typing import Any

from openmagpie_schema.openbower import (
    OpenBowerSignalListResponse,
    OpenBowerSignalMutationResponse,
    OpenBowerSignalWire,
)

from .. import routes
from ..http import MagpieClient

__all__ = ["OpenBowerSignalApi", "OpenBowerSignalMutationResponse", "OpenBowerSignalWire"]


def _dry(dry_run: bool) -> dict[str, str] | None:
    return {"dry_run": "true"} if dry_run else None


class OpenBowerSignalApi:
    """Resource client for `/v1/openbower/signals`."""

    def __init__(self, http: MagpieClient) -> None:
        self._http = http

    def list(self, *, after: str | None = None, limit: int | None = None) -> OpenBowerSignalListResponse:
        """One page, newest first; pass the previous page's `next_cursor` as
        `after` (opaque). `next_cursor` is None when no more rows exist."""
        params: dict[str, Any] = {}
        if after:
            params["after"] = after
        if limit is not None:
            params["limit"] = limit
        raw = self._http.get(routes.openbower_signals.collection, params=params or None)
        return OpenBowerSignalListResponse.model_validate(raw)

    def get(self, signal_id: str) -> OpenBowerSignalWire:
        return OpenBowerSignalWire.model_validate(self._http.get(routes.openbower_signals.detail(signal_id)))

    def create(self, body: dict[str, Any], *, dry_run: bool = False) -> OpenBowerSignalMutationResponse:
        """Make a signal in OpenBower with the account's connection and save
        it; a dry run checks the name and the connection, making nothing."""
        raw = self._http.post(routes.openbower_signals.collection, json_body=body, params=_dry(dry_run))
        return OpenBowerSignalMutationResponse.model_validate(raw)

    def import_signal(self, body: dict[str, Any], *, dry_run: bool = False) -> OpenBowerSignalMutationResponse:
        """Save an existing signal by its webhook URL; a dry run reads its columns."""
        raw = self._http.post(routes.openbower_signals.import_, json_body=body, params=_dry(dry_run))
        return OpenBowerSignalMutationResponse.model_validate(raw)

    def update(self, signal_id: str, body: dict[str, Any], *, dry_run: bool = False) -> OpenBowerSignalMutationResponse:
        """A partial edit: `body` holds only what changes."""
        raw = self._http.patch(routes.openbower_signals.detail(signal_id), json_body=body, params=_dry(dry_run))
        return OpenBowerSignalMutationResponse.model_validate(raw)

    def refresh(self, signal_id: str) -> OpenBowerSignalMutationResponse:
        """Its columns read again from OpenBower."""
        raw = self._http.post(routes.openbower_signals.refresh(signal_id), json_body={})
        return OpenBowerSignalMutationResponse.model_validate(raw)

    def delete(self, signal_id: str) -> None:
        self._http.delete(routes.openbower_signals.detail(signal_id))
