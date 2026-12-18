"""What a saved webhook write answers when it can't be taken."""

from __future__ import annotations


class WebhookRefused(ValueError):
    """A saved webhook write that can't be taken, naming the `field` it's
    about (`name`, `url`, `auth.bearer.token`, `headers.X-Team`), so the 400
    puts it under that field."""

    def __init__(self, message: str, field: str) -> None:
        super().__init__(message)
        self.field = field


class WebhookGone(LookupError):
    """The webhook an edit was writing to was deleted meanwhile (the view's
    404); it isn't brought back."""


class WebhookChanged(RuntimeError):
    """Another edit wrote the webhook after this one read it (the view's
    409): refused, never merged over it."""

    def __init__(self, webhook_id: str) -> None:
        super().__init__(f"webhook {webhook_id} changed while this edit was made: reload it and try again")
