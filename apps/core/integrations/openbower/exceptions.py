"""What goes wrong talking to OpenBower. The client's errors
(`OpenBowerError` and below) say what OpenBower answered, for this
package's own services to translate; the `SignalError`s are what a caller
outside it sees, said for the person who asked. A connection that can't be
used is `integrations.services.ConnectionNeeded`, never one of these."""

from __future__ import annotations


class OpenBowerError(Exception):
    """A call to OpenBower that didn't give what was asked. Its message never
    carries a key or a webhook URL."""


class AddressBlocked(OpenBowerError):
    """The outbound policy refuses the address: its scheme or IP literal, or
    where it resolved at connect time (the pinned transport's `SsrfBlocked`).
    Its message is the reason, in words."""


class InvalidAddress(OpenBowerError):
    """An address the policy let through but the HTTP client won't call (a
    row saved before a check got stricter). Its message never carries the
    address (a webhook URL's path holds its token)."""


class Unreachable(OpenBowerError):
    """No answer (`status` None: the transport's error is `reason`), or one
    saying OpenBower can't answer now (`status`, an outage)."""

    def __init__(self, reason: str, *, status: int | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.status = status


class KeyRefused(OpenBowerError):
    """OpenBower didn't accept the API key (401 / 403)."""


class Refused(OpenBowerError):
    """OpenBower refused the request: its `status` and its own words
    (`detail`, bounded). `gone` when a webhook URL no longer works (a
    rotated or deleted signal's)."""

    def __init__(self, status: int, detail: str, *, gone: bool = False) -> None:
        super().__init__(f"{status}: {detail}")
        self.status = status
        self.detail = detail
        self.gone = gone


class AnsweredOddly(OpenBowerError):
    """A success whose body isn't what the route answers."""


class SignalError(Exception):
    """A signal request that can't be carried out as asked, in words for the
    person who made it: the request's to fix, unless it's a
    `SignalUnreachable` / `SignalAnsweredOddly` (OpenBower's fault). `field`
    names the setting it's about (`webhook_url`, `name`), for a form to show
    it under; None when it's about none. What each answers over HTTP is
    `..api`'s. Never carries the key or a webhook URL."""

    def __init__(self, message: str, *, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field


class SignalUnreachable(SignalError):
    """OpenBower did not answer, or answered that it could not now."""


class SignalAnsweredOddly(SignalError):
    """OpenBower answered with something it shouldn't have."""


class SignalCreatedOddly(SignalAnsweredOddly):
    """OpenBower created the signal, but its answer can't be used as asked
    (a column missing): the signal exists in OpenBower as `external_id` /
    `label`, so the caller can say so; `reason` is what was wrong."""

    def __init__(self, reason: str, *, external_id: str, label: str) -> None:
        super().__init__(reason)
        self.reason = reason
        self.external_id = external_id
        self.label = label
