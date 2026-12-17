"""Rendering for `magpie webhook` reads: the `list` columns and the detail
field-table (as `feed`'s). Secrets come masked from the server."""

from __future__ import annotations

from urllib.parse import urlsplit

from openmagpie_schema.watch_actions import ApiKeyAuth

from ... import console
from ...api.webhook import WebhookMutationResponse, WebhookWire
from .._shared import col


def _host(url: object) -> str:
    """Where a webhook sends: its URL's host (the path is masked anyway)."""
    return urlsplit(str(url)).hostname or console.EMPTY


# Default `webhook list` columns: what it's called and where it sends.
_WEBHOOK_COLUMNS = [
    col("ID:id"),
    col("NAME:name"),
    col("SENDS TO:url", fmt=_host),
]


def _auth_value(webhook: WebhookWire) -> str:
    """The `auth` cell: its kind, with the header an API key goes in."""
    auth = webhook.auth
    if auth is None:
        return "none"
    if isinstance(auth, ApiKeyAuth):
        return f"{auth.kind.value} ({auth.header})"
    return auth.kind.value


def _print_webhook(webhook: WebhookWire | WebhookMutationResponse, title: str) -> None:
    """A webhook as a FIELD | VALUE table, like every other detail view."""
    console.header(title)
    rows: list[tuple[str, str]] = [
        ("name", webhook.name),
        ("url", webhook.url),
        ("method", webhook.method.value),
        ("auth", _auth_value(webhook)),
        ("headers", ", ".join(webhook.headers) or console.EMPTY),
    ]
    columns: list[console.Column[tuple[str, str]]] = [
        console.Column("FIELD", lambda kv: kv[0], width=16),
        console.Column("VALUE", lambda kv: kv[1], width=64),
    ]
    console.table(rows, columns)
