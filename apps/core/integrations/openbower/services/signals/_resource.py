"""A saved signal as a step's resource (`SignalResourceMixin`, on
`OpenBowerSignalService`): what a step pointing at saved signals asks, one by
id, which of some ids are the account's, their names, and a lock while the
step is written. The same four `WebhookService` answers for saved webhooks,
which is what `watches`' resource kind specs (`_KIND_SPECS`) ask of each kind."""

from __future__ import annotations

import json
from collections.abc import Iterable

from openmagpie_schema.urls import check_delivery_url
from vault.box import SecretsUnreadable
from vault.models import Secret
from vault.services import SecretService, read_owned_secret

from ....models import OpenBowerSignal
from ._secret import SECRET_OWNER_KIND, URL_KEY


class SignalResourceMixin:
    """For a service bound to `account_id`."""

    account_id: str
    vault: SecretService

    def find_by_id(self, signal_id: str) -> OpenBowerSignal | None:
        """The account's saved signal `signal_id`, or None."""
        return OpenBowerSignal.objects.filter(id=signal_id, account_id=self.account_id).first()

    def existing_ids(self, signal_ids: Iterable[str], /) -> set[str]:
        """Of `signal_ids`, the ones that are saved signals of this account,
        in one query."""
        rows = OpenBowerSignal.objects.filter(account_id=self.account_id, id__in=set(signal_ids))
        return {str(signal_id) for signal_id in rows.values_list("id", flat=True)}

    def names(self, signal_ids: Iterable[str]) -> dict[str, str]:
        """Each of these signals' name, by id, in one query (one another
        account's, or gone, has no key). Unpaged: callers pass a chain's
        pointers, at most `PATH_MAX_ACTIONS`."""
        wanted = {signal_id for signal_id in signal_ids if signal_id}
        if not wanted:
            return {}
        rows = OpenBowerSignal.objects.filter(account_id=self.account_id, id__in=wanted).values_list("id", "name")
        return {str(signal_id): name for signal_id, name in rows}

    def lock_existing(self, signal_ids: Iterable[str]) -> set[str]:
        """Lock these signals while a step pointing at them is written (`FOR
        NO KEY UPDATE`) and return the ids still there, in a fixed order so
        two writers can't deadlock (as `WebhookService.lock_existing`). A
        signal's delete doesn't take the matching `FOR UPDATE` yet (its in-use
        refusal is the next change), so for now this only orders writers.

        Stronger than the guard needs, on purpose: `FOR NO KEY UPDATE` also
        conflicts with itself and with an edit of the signal, so step saves
        pointing at one signal, and its edit in Settings, take turns for the
        length of each save's transaction (short: a chain write). `FOR KEY
        SHARE`, what Postgres's own foreign keys take, would block only the
        delete, but Django can't ask for it without raw SQL; worth it only if
        saves on one signal ever queue noticeably."""
        wanted = sorted({signal_id for signal_id in signal_ids if signal_id})
        if not wanted:
            return set()
        rows = (
            OpenBowerSignal.objects.select_for_update(no_key=True)
            .filter(account_id=self.account_id, id__in=wanted)
            .order_by("id")
            .values_list("id", flat=True)
        )
        return {str(signal_id) for signal_id in rows}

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
