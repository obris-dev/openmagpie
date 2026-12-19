"""An account's saved OpenBower signals: import (by webhook URL, no
connection needed), list, read, edit (rename; a new URL for the same signal,
a rotated token, a partial edit: what it leaves out stays), refresh
columns, delete. The one place `OpenBowerSignal`
rows are read or written, and the one place a signal's webhook URL is opened
(through the vault: its path holds the signal's token). What OpenBower says
of a signal is `RemoteSignalsMixin`'s.

The row and its URL are written as `vault.SecretOwnerWrites` writes any
owner's (the vault its own store; an edit writes only what changed, and is
refused when another edit wrote the row since it was read)."""

from __future__ import annotations

import builtins
import json
import logging
from collections.abc import Sequence
from functools import cached_property

from common.delivery_policy import delivery_url_block_reason
from openmagpie_schema.masking import REDACTED, looks_redacted_url, redact_url
from openmagpie_schema.openbower import OpenBowerSignalEdit, OpenBowerSignalImport
from vault.box import SecretsUnreadable
from vault.models import Secret
from vault.owners import SecretOwnerKind
from vault.services import SecretOwner, SecretOwnerWrites, SecretService

from ....models import OpenBowerSignal
from ..client import SignalColumn
from ._errors import SignalChanged, SignalGone, SignalRefused
from ._remote import WEBHOOK_URL_FIELD, RemoteSignalsMixin

logger = logging.getLogger("integrations.openbower")

_NAME = "name"
# What the vault holds for a saved signal: a JSON object of its secret
# fields (the webhook URL alone today).
_URL_KEY = "webhook_url"
# What holds a saved signal's secret, as the vault records it.
SECRET_OWNER_KIND = SecretOwnerKind.OPENBOWER_SIGNAL

URL_UNREADABLE = "The saved webhook URL can't be used anymore. Enter it again."
URL_MASKED = f"Enter the webhook URL, not {REDACTED}."
OTHER_SIGNAL = "This webhook URL is another signal's. Import it as its own."


def origin_of(webhook_url: str) -> str:
    """A webhook URL's scheme, host and port, as a read shows it masked
    (`redact_url`'s own scheme/host/port, so the two never differ)."""
    return redact_url(webhook_url).removesuffix(f"/{REDACTED}")


class OpenBowerSignalService(RemoteSignalsMixin):
    """OpenBower signals of one account: the saved ones, and what OpenBower
    says of any."""

    class Global:
        """Across accounts: what the vault's sweep asks."""

        @staticmethod
        def secret_id_by_signal_id(signal_ids: Sequence[str]) -> dict[str, str]:
            """A map of each of these saved signals' ids to the id of the
            secret it points at now; one that's gone is missing from it. The
            vault's sweep asks a batch at a time (`vault.owners`)."""
            rows = OpenBowerSignal.objects.filter(id__in=signal_ids).values_list("id", "secret_id")
            return {str(signal_id): str(secret_id) for signal_id, secret_id in rows}

    def __init__(self, *, account_id: str) -> None:
        if not account_id:
            raise ValueError("OpenBowerSignalService needs an account_id")
        self.account_id = account_id

    @cached_property
    def vault(self) -> SecretService:
        return SecretService(account_id=self.account_id)

    @cached_property
    def writes(self) -> SecretOwnerWrites:
        owner = SecretOwner(
            objects=OpenBowerSignal.objects,
            kind=SECRET_OWNER_KIND,
            gone=SignalGone,
            changed=SignalChanged,
            taken=self._taken,
        )
        return SecretOwnerWrites(owner, self.vault)

    # ── reads ──────────────────────────────────────────────────────────

    def list(self, *, after: str | None, limit: int) -> builtins.list[OpenBowerSignal]:
        """Newest first, `limit` rows after the cursor id `after`."""
        rows = OpenBowerSignal.objects.filter(account_id=self.account_id)
        if after:
            rows = rows.filter(id__lt=after)
        return list(rows.order_by("-id")[:limit])

    def get(self, signal_id: str) -> OpenBowerSignal:
        """The account's saved signal `signal_id` (its own id, not
        OpenBower's); raises `OpenBowerSignal.DoesNotExist`."""
        return OpenBowerSignal.objects.get(id=signal_id, account_id=self.account_id)

    def webhook_url_of(self, signal: OpenBowerSignal) -> str | None:
        """The saved webhook URL, opened from the vault; None when the key
        doesn't open it, or it's gone (it's entered again)."""
        self._assert_scope(signal)
        try:
            raw = json.loads(self.vault.open(signal.secret_id, owner_kind=SECRET_OWNER_KIND, owner_id=str(signal.id)))
        except (SecretsUnreadable, Secret.DoesNotExist, ValueError):
            logger.warning("openbower signal %s: its saved webhook URL can't be read", signal.id)
            return None
        url = raw.get(_URL_KEY) if isinstance(raw, dict) else None
        return url if isinstance(url, str) and url else None

    # ── writes ─────────────────────────────────────────────────────────

    def import_signal(self, *, user_id: str, data: OpenBowerSignalImport, dry_run: bool) -> OpenBowerSignal:
        """A signal saved by its webhook URL: its id from the URL's path, its
        columns read from OpenBower. A dry run reads them and saves nothing.
        Refused (`SignalRefused`, naming the field) for a name taken, a signal
        already saved, a URL the policy refuses or OpenBower doesn't know."""
        url = self._checked_url(data.webhook_url)
        external_id = self.external_id_of(url)
        self._refuse_taken(name=data.name, external_id=external_id, keep=None)
        columns = self.read_columns(url)
        signal = OpenBowerSignal(
            user_id=user_id,
            account_id=self.account_id,
            name=data.name,
            external_id=external_id,
            origin=origin_of(url),
            columns=_dumped(columns),
        )
        if not dry_run:
            self.writes.create(signal, _secret(url))
        return signal

    def update(self, signal: OpenBowerSignal, data: OpenBowerSignalEdit, *, dry_run: bool) -> OpenBowerSignal:
        """Rename it, or give it a new webhook URL for the same signal (a
        rotated token; its columns read again); what `data` leaves out
        stays. Writes only what changed: a new URL on the same server with
        the same columns replaces the secret in place. Raises
        `SignalChanged` when another edit wrote it since it was read,
        `SignalGone` when it was deleted."""
        self._assert_scope(signal)
        fields: dict[str, object] = {}
        if data.name is not None and data.name != signal.name:
            self._refuse_taken(name=data.name, external_id=None, keep=str(signal.id))
            fields[_NAME] = data.name
        secret: str | None = None
        if data.webhook_url is not None:
            url = self._checked_url(data.webhook_url)
            if self.external_id_of(url) != signal.external_id:
                raise SignalRefused(OTHER_SIGNAL, WEBHOOK_URL_FIELD)
            columns = _dumped(self.read_columns(url))
            if (origin := origin_of(url)) != signal.origin:
                fields["origin"] = origin
            if columns != signal.columns:
                fields["columns"] = columns
            secret = _secret(url)
        # On the row first, so a unique key taken meanwhile is refused by
        # the new name (`_taken`), and a dry run shows what it would save.
        for name, value in fields.items():
            setattr(signal, name, value)
        if not dry_run and (fields or secret is not None):
            self.writes.update(signal, value=secret, fields=fields)
        return signal

    def refresh(self, signal: OpenBowerSignal) -> OpenBowerSignal:
        """Its columns read again from OpenBower (a column added, renamed or
        removed there); written only when they changed."""
        self._assert_scope(signal)
        url = self.webhook_url_of(signal)
        if url is None:
            raise SignalRefused(URL_UNREADABLE, WEBHOOK_URL_FIELD)
        columns = _dumped(self.read_columns(url))
        if columns != signal.columns:
            self.writes.update(signal, value=None, fields={"columns": columns})
        return signal

    def delete(self, signal: OpenBowerSignal) -> None:
        """The row, then its URL once the delete commits. It stays in
        OpenBower."""
        self._assert_scope(signal)
        self.writes.delete(signal)

    # ── helpers ────────────────────────────────────────────────────────

    def _checked_url(self, url: str) -> str:
        """A webhook URL as typed, checked before OpenBower is asked: never
        a masked one (a read's stand-in is never sent back), and one the
        outbound policy takes."""
        if looks_redacted_url(url):
            raise SignalRefused(URL_MASKED, WEBHOOK_URL_FIELD)
        if reason := delivery_url_block_reason(url):
            raise SignalRefused(f"This server can't send to that address: {reason}.", WEBHOOK_URL_FIELD)
        return url

    def _refuse_taken(self, *, name: str, external_id: str | None, keep: str | None) -> None:
        """Refused when another saved signal has this name, or is this
        signal (`external_id`, OpenBower's id)."""
        others = OpenBowerSignal.objects.filter(account_id=self.account_id)
        if keep is not None:
            others = others.exclude(id=keep)
        if external_id is not None and (saved := others.filter(external_id=external_id).first()):
            raise SignalRefused(f"This signal is already saved as {saved.name}.", WEBHOOK_URL_FIELD)
        if others.filter(name=name).exists():
            raise SignalRefused(f"Another signal is named {name}.", _NAME)

    def _taken(self, signal: OpenBowerSignal) -> SignalRefused:
        """The refusal for a unique key taken between the check and the
        write: whichever it was."""
        try:
            self._refuse_taken(name=signal.name, external_id=signal.external_id, keep=str(signal.id))
        except SignalRefused as exc:
            return exc
        return SignalRefused(f"Another signal is named {signal.name}.", _NAME)

    def _assert_scope(self, signal: OpenBowerSignal) -> None:
        if signal.account_id != self.account_id:
            raise ValueError(f"signal {signal.id} is not in account {self.account_id}")


def _dumped(columns: builtins.list[SignalColumn]) -> builtins.list[dict[str, str]]:
    return [column.model_dump() for column in columns]


def _secret(url: str) -> str:
    return json.dumps({_URL_KEY: url})
