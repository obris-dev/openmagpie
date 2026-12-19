"""A saved signal as a step's resource (`SignalResourceMixin`, on
`OpenBowerSignalService`): the account's signal rows as a step pointing at one
asks of them (one by id, which ids are the account's, their names, a lock while
the step is written and one for a delete: `common.resource_rows`, shared with
`WebhookService`; it's what `watches`' resource kind specs ask of each kind),
and a saved signal's webhook URL as a push reads it."""

from __future__ import annotations

import json

from common.resource_rows import ResourceRowsMixin
from openmagpie_schema.urls import check_delivery_url
from vault.box import SecretsUnreadable
from vault.models import Secret
from vault.services import SecretService, read_owned_secret

from ....models import OpenBowerSignal
from ._secret import SECRET_OWNER_KIND, URL_KEY


class SignalResourceMixin(ResourceRowsMixin[OpenBowerSignal]):
    """For a service bound to `account_id`: its saved signals' rows (one by
    id, which ids are the account's, their names, a lock while a step is
    written and one for a delete: `ResourceRowsMixin`'s), and a saved signal's
    URL as a push reads it."""

    model = OpenBowerSignal
    vault: SecretService

    def sendable_url_by_id(self, signal_id: str) -> str:
        """Saved signal `signal_id`'s webhook URL, checked as an import checks
        one, as a push needs it, read through `read_owned_secret`: raises
        `SecretOwnerGone` when the signal isn't the account's (or was deleted
        meanwhile), `SecretsUnreadable` when this server's key doesn't open
        it, `ValueError` when today's checks refuse it. Logs nothing: the
        caller says what it means for its push."""
        url = read_owned_secret(lambda: self.find_by_id(signal_id), self._stored_url)
        check_delivery_url(url)
        return url

    def _stored_url(self, signal: OpenBowerSignal) -> str:
        """The URL as the vault holds it (`signal_secret`'s JSON). Raises
        `SecretsUnreadable` when the vault doesn't give it: the secret gone,
        sealed under another key, or not that shape."""
        try:
            raw = json.loads(self.vault.open(signal.secret_id, owner_kind=SECRET_OWNER_KIND, owner_id=str(signal.id)))
        except (Secret.DoesNotExist, ValueError) as exc:
            raise SecretsUnreadable() from exc
        url = raw.get(URL_KEY) if isinstance(raw, dict) else None
        if not isinstance(url, str) or not url:
            raise SecretsUnreadable()
        return url
