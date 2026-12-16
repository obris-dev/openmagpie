"""Where a webhook sends and how it signs in: `url`, `method`, `headers` and
`auth`, with their checks, the send rule (`sent_headers`) and the masking of
every secret among them (the URL path/query, each header value, the auth's
secret). A webhook step's target (`WebhookConfig` builds on it), apart from
the step so another config can share it and send and mask the same way.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, ValidationInfo, field_validator

from openmagpie_schema.watch_enums import WebhookMethod

from ._secrets import REDACTED, SecretNotKeptError, looks_redacted_url, redact_url
from ._url import check_delivery_url, restore_masked_url
from ._webhook_auth import WebhookAuth


class WebhookTargetFields(BaseModel):
    """A webhook's target. Sends to `url` via `method` (POST | PUT | PATCH)
    with `headers` (sent verbatim) and `auth`'s header (`_webhook_auth`:
    Bearer, Basic or an API key; that header can't also be in `headers`)."""

    url: str
    method: WebhookMethod = WebhookMethod.POST
    headers: dict[str, str] = Field(default_factory=dict)
    auth: WebhookAuth | None = Field(
        default=None,
        description=(
            "How it signs in to the receiver: a Bearer token, Basic username and password, or a key in a named "
            "header; the server builds the header. Its token, password or key reads back as `***`, and `***` "
            "sent back keeps the saved one."
        ),
    )

    # An older client drops `auth` (its model ignores the key): kept, so its
    # save is refused rather than the auth lost. Declared here, by the piece
    # that owns `auth`, so every config built on it keeps it.
    KEPT_WHEN_SAVED: ClassVar[Mapping[str, str]] = {"auth": "`auth: null` to remove it"}

    @field_validator("url")
    @classmethod
    def _validate_url(cls, v: str) -> str:
        return check_delivery_url(v)

    @field_validator("auth")
    @classmethod
    def _one_auth_header(cls, auth: WebhookAuth | None, info: ValidationInfo) -> WebhookAuth | None:
        """`auth` sends its own header; `headers` can't also set it. Checked
        on `auth` (declared after `headers`), so the refusal is under it."""
        headers = info.data.get("headers") or {}
        if auth is not None:
            name = auth.header_name()
            if any(header.strip().lower() == name.lower() for header in headers):
                raise ValueError(f"`headers` has an {name} header, which `auth` sets: remove one")
        return auth

    def sent_headers(self) -> dict[str, str]:
        """The headers a send carries: `headers`, and `auth`'s when set."""
        sent = dict(self.headers)
        if self.auth is not None:
            sent[self.auth.header_name()] = self.auth.header_value()
        return sent

    def target_redacted(self) -> dict[str, Any]:
        """The target's secrets masked: the URL path/query, every header value
        and `auth`'s secret. The read path never sees a live token."""
        return {
            "url": redact_url(self.url),
            "headers": dict.fromkeys(self.headers, REDACTED),
            "auth": self.auth.redacted() if self.auth is not None else None,
        }

    def target_restored(self, prior: WebhookTargetFields | None) -> dict[str, Any]:
        """The target's secrets left masked, restored from `prior`.

        URL restore is by EXACT match, not shape: the URL is restored only if
        the operator submitted back precisely the masked form shown for the
        prior (`redact_url(prior.url)`), so a real URL that merely ends in
        `/***` survives. Headers restore on the exact `***` sentinel by name;
        a header left masked with no prior value raises (re-enter it), and so
        does `auth`'s secret left masked with no saved auth of its kind. A
        secret is restored only to the host it was saved for: one left masked
        while the URL moves to another host raises (re-enter it), so a saved
        token can't be sent somewhere new by someone who never saw it."""
        url = restore_masked_url(self.url, prior.url if prior is not None else None)
        moved = prior is not None and _host(url) != _host(prior.url)
        headers: dict[str, str] = {}
        for name, value in self.headers.items():
            if value != REDACTED:
                headers[name] = value
            elif prior is not None and name in prior.headers and not moved:
                headers[name] = prior.headers[name]
            elif moved:
                raise SecretNotKeptError(
                    f"the URL's host changed: enter header {name!r}'s value again", f"headers.{name}"
                )
            else:
                raise SecretNotKeptError(f"header {name!r}'s value can't be {REDACTED}", f"headers.{name}")
        auth = self.auth
        if auth is not None and auth.secret_value() == REDACTED and moved:
            raise SecretNotKeptError(f"the URL's host changed: enter the {auth.SECRET_FIELD} again", auth.secret_path())
        if auth is not None:
            auth = auth.restored(prior.auth if prior is not None else None)
        return {"url": url, "headers": headers, "auth": auth}

    def target_has_masked(self) -> bool:
        """Conservative: does the target look like it still carries a masked
        URL, header or auth secret? Shape-based (`looks_redacted_url`); a false
        positive is a safe refusal, never a silent secret swap."""
        return (
            looks_redacted_url(self.url)
            or (self.auth is not None and self.auth.secret_value() == REDACTED)
            or any(value == REDACTED for value in self.headers.values())
        )


def _host(url: str) -> tuple[str | None, int | None]:
    """Where `url` sends: its host and port (None for one that can't be read)."""
    try:
        parts = urlsplit(url)
        return parts.hostname, parts.port
    except ValueError:
        return None, None
