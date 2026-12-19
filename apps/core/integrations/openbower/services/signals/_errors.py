"""What a saved signal's write answers when it can't be taken (as a saved
webhook's, `webhooks/services/_errors.py`). What OpenBower answered is
`..exceptions`' `SignalError`s; these are about the account's own row."""

from __future__ import annotations

from ...exceptions import SignalError


class SignalRefused(SignalError):
    """A saved signal write that can't be taken, naming the `field` it's
    about (`name`, `webhook_url`), so the 400 puts it under that field: a
    name or signal already saved, a masked or policy-refused URL, another
    signal's URL. A `SignalError`, so a view answers both the same way."""

    def __init__(self, message: str, field: str) -> None:
        super().__init__(message, field=field)


class SignalGone(LookupError):
    """The saved signal an edit was writing to was deleted meanwhile (the
    view's 404); it isn't brought back."""


class SignalChanged(RuntimeError):
    """Another edit wrote the saved signal after this one read it (the
    view's 409): refused, never merged over it."""

    def __init__(self, signal_id: str) -> None:
        super().__init__("This signal changed meanwhile. Reload it and try again.")
        self.signal_id = signal_id
