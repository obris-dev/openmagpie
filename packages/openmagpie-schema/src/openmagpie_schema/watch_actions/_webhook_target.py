"""Where a webhook sends and how it signs in: `url`, `method`, `headers` and
`auth`, with their checks, the send rule (`sent_headers`) and the masking of
every secret among them (the URL path/query, each header value, the auth's
secret). A model of its own: a saved webhook's target is one, and a webhook
step that sends to its own URL has one (`WebhookConfig.own_target`), so both
send and mask the same way. `TargetFields` is the fields and their checks
alone, for the step's config, whose `url` is optional (it may point at a
saved webhook instead).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Annotated, Any, ClassVar
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, Field, ValidationInfo, field_validator

from openmagpie_schema.text import StoredStr
from openmagpie_schema.watch_enums import WebhookMethod

from ._secrets import REDACTED, SecretNotKeptError, looks_redacted_url, redact_url
from ._url import check_delivery_url, restore_masked_url
from ._webhook_auth import HEADER_NAME_PATTERN, WebhookAuth, _header_safe

# A header's value: sent as it is, so plain ASCII with no line break (the
# HTTP client can't send anything else), trimmed. Refused under
# `headers.<name>`.
HeaderValue = Annotated[str, AfterValidator(lambda value: _header_safe(value, "the value"))]


class TargetFields(BaseModel):
    """A target's fields and their checks: `url` (optional here; a
    `WebhookTarget` requires it), `method` (POST | PUT | PATCH), `headers`
    (sent verbatim) and `auth` (`_webhook_auth`: Bearer, Basic or an API key,
    whose header can't also be in `headers`)."""

    url: StoredStr | None = None
    method: WebhookMethod = WebhookMethod.POST
    headers: dict[str, HeaderValue] = Field(default_factory=dict)
    auth: WebhookAuth | None = Field(
        default=None,
        description=(
            "How it signs in to the receiver: a Bearer token, Basic username and password, or a key in a named "
            "header; the server builds the header. Its token, password or key reads back as `***`, and `***` "
            "sent back keeps the saved one."
        ),
    )

    # An older client drops `auth` (its model ignores the key): a step's save
    # that leaves out a saved `auth` is refused rather than the auth lost
    # (`client_outdated`). Declared here, by the piece that owns `auth`, so
    # every step config built on it keeps it. A saved webhook instead keeps
    # whatever an edit leaves out (`webhooks` service, `KEPT_WHEN_OMITTED`).
    KEPT_WHEN_SAVED: ClassVar[Mapping[str, str]] = {"auth": "`auth: null` to remove it"}

    @field_validator("url")
    @classmethod
    def _validate_url(cls, v: str | None) -> str | None:
        return None if v is None else check_delivery_url(v)

    @field_validator("headers")
    @classmethod
    def _check_header_names(cls, headers: dict[str, str]) -> dict[str, str]:
        for name in headers:
            if not name.strip():
                raise ValueError("a header has no name")
            if not re.fullmatch(HEADER_NAME_PATTERN, name):
                raise ValueError(f"header {name.strip()!r} can't have spaces or marks like : / ( )")
        return headers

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


class WebhookTarget(TargetFields):
    """A webhook's target: where it sends (`url`, required) and how, with the
    send rule and the masking and restoring of its secrets."""

    url: StoredStr

    def sent_headers(self, body: bytes) -> dict[str, str]:
        """The headers a send of `body` (the exact bytes sent) carries:
        `headers`, and `auth`'s when set. The body is passed so an auth kind
        that signs it can; the kinds today don't read it."""
        sent = dict(self.headers)
        if self.auth is not None:
            sent.update(self.auth.headers_for(body))
        return sent

    def target_redacted(self) -> dict[str, Any]:
        """The target's secrets masked: the URL path/query, every header value
        and `auth`'s secret. The read path never sees a live token."""
        return {
            "url": redact_url(self.url),
            "headers": dict.fromkeys(self.headers, REDACTED),
            "auth": self.auth.redacted() if self.auth is not None else None,
        }

    def target_restored(self, prior: WebhookTarget | None) -> dict[str, Any]:
        """The target's secrets left masked, restored from `prior`.

        URL restore is by EXACT match, not shape: the URL is restored only if
        the operator submitted back precisely the masked form shown for the
        prior (`redact_url(prior.url)`), so the saved URL is kept even when it
        ends in `/***` itself; a new URL that only looks masked is refused
        (below). Headers restore on the exact `***` sentinel by name;
        a header left masked with no prior value raises (re-enter it), and so
        does `auth`'s secret left masked with no saved auth of its kind. A
        secret is restored only to the host it was saved for: one left masked
        while the URL moves to another scheme, host or port raises (re-enter it), so
        a saved token can't be sent somewhere new, or over plain http, by
        someone who never saw it. A URL still masked after that (none saved
        to restore it from) is refused."""
        url = restore_masked_url(self.url, prior.url if prior is not None else None)
        if looks_redacted_url(url) and (prior is None or url != prior.url):
            # Left masked with nothing it was shown for (none saved, a saved
            # webhook before, or another saved URL): it would be saved, and
            # sent to, as typed.
            raise SecretNotKeptError(f"the URL can't be {REDACTED}: enter it", "url")
        moved = prior is not None and _origin(url) != _origin(prior.url)
        headers: dict[str, str] = {}
        for name, value in self.headers.items():
            if value != REDACTED:
                headers[name] = value
            elif prior is not None and name in prior.headers and not moved:
                headers[name] = prior.headers[name]
            elif moved:
                raise SecretNotKeptError(
                    f"the URL changed where it sends: enter header {name!r}'s value again", f"headers.{name}"
                )
            else:
                raise SecretNotKeptError(f"header {name!r}'s value can't be {REDACTED}", f"headers.{name}")
        auth = self.auth
        if auth is not None and auth.secret_value() == REDACTED and moved:
            raise SecretNotKeptError(
                f"the URL changed where it sends: enter the {auth.SECRET_FIELD} again", auth.secret_path()
            )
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


_DEFAULT_PORTS = {"http": 80, "https": 443}


def _origin(url: str) -> tuple[str, str | None, int | None]:
    """Where `url` sends: its scheme, host and port (a default port as its
    number, so `https://h` and `https://h:443` are the same place)."""
    try:
        parts = urlsplit(url)
        scheme = parts.scheme.lower()
        return scheme, parts.hostname, parts.port or _DEFAULT_PORTS.get(scheme)
    except ValueError:
        return "", None, None
