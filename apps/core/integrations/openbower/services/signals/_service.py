"""An account's saved OpenBower signals: import (by webhook URL, no
connection needed), list, read, edit (rename; a new URL for the same signal,
a rotated token, a partial edit: what it leaves out stays), refresh
columns, delete. With its mixins, the one place `OpenBowerSignal` rows are
read or written, and the one place a signal's webhook URL is opened (through
the vault: its path holds the signal's token). What OpenBower says of a
signal is `OpenBowerAPIMixin`'s; what a step pointing at one asks is
`SignalResourceMixin`'s.

The row and its URL are written as `vault.SecretOwnerWrites` writes any
owner's (the vault its own store; an edit writes only what changed, and is
refused when another edit wrote the row since it was read)."""

from __future__ import annotations

import builtins
import json
import logging
from collections.abc import Sequence
from functools import cached_property

from django.db import DatabaseError

from common.delivery_policy import delivery_url_block_reason
from common.outbound_policy import WEBHOOK_POLICY
from openmagpie_schema.masking import REDACTED, looks_redacted_url, redact_url
from openmagpie_schema.openbower import (
    OPENBOWER_SIGNAL_NAME_MAX,
    OpenBowerSignalCreate,
    OpenBowerSignalEdit,
    OpenBowerSignalImport,
)
from vault.box import SecretsUnreadable
from vault.models import Secret
from vault.services import SecretOwner, SecretOwnerWrites, SecretService

from ....models import OpenBowerSignal
from ...exceptions import SignalAnsweredOddly, SignalCreatedOddly, SignalError, SignalUnreachable
from ..client import SignalColumn
from ._errors import SignalChanged, SignalGone, SignalRefused
from ._openbower_api import (
    IMPORT_NEXT,
    WEBHOOK_URL_FIELD,
    NextStep,
    OpenBowerAPIMixin,
)
from ._resource import SignalResourceMixin
from ._secret import SECRET_OWNER_KIND, URL_KEY, signal_secret

logger = logging.getLogger("integrations.openbower")

_NAME = "name"
# How many numbered names a made signal tries when its name was taken.
_FREE_NAME_TRIES = 20
# A signal made in OpenBower that couldn't be saved here.
MADE_NOT_SAVED = "The signal was made in OpenBower but couldn't be saved here."

URL_UNREADABLE = "The saved webhook URL can't be used anymore. Enter it again."
URL_MASKED = f"Enter the webhook URL, not {REDACTED}."
OTHER_SIGNAL = "This webhook URL is another signal's. Import it as its own."


def origin_of(webhook_url: str) -> str:
    """A webhook URL's scheme, host and port, as a read shows it masked
    (`redact_url`'s own scheme/host/port, so the two never differ)."""
    return redact_url(webhook_url).removesuffix(f"/{REDACTED}")


class OpenBowerSignalService(OpenBowerAPIMixin, SignalResourceMixin):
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

    def find_by_external_id(self, external_id: str) -> OpenBowerSignal | None:
        """The account's saved signal for OpenBower's `external_id`, if it's saved."""
        return OpenBowerSignal.objects.filter(account_id=self.account_id, external_id=external_id).first()

    def webhook_url_of(self, signal: OpenBowerSignal) -> str | None:
        """The saved webhook URL, opened from the vault; None when the key
        doesn't open it, or it's gone (it's entered again)."""
        self._assert_scope(signal)
        try:
            raw = json.loads(self.vault.open(signal.secret_id, owner_kind=SECRET_OWNER_KIND, owner_id=str(signal.id)))
        except (SecretsUnreadable, Secret.DoesNotExist, ValueError):
            logger.warning("openbower signal %s: its saved webhook URL can't be read", signal.id)
            return None
        url = raw.get(URL_KEY) if isinstance(raw, dict) else None
        return url if isinstance(url, str) and url else None

    # ── writes ─────────────────────────────────────────────────────────

    def create(
        self, *, user_id: str, data: OpenBowerSignalCreate, dry_run: bool, next_step: NextStep = IMPORT_NEXT
    ) -> OpenBowerSignal:
        """A new signal made in OpenBower with the account's connection (its
        label the name), then saved here with the columns OpenBower made.
        Refused before anything is made for a name taken (`SignalRefused`) or
        a connection that can't be used (`ConnectionNeeded`); a dry run checks
        both and makes nothing, its columns the ones asked for, unkeyed. Once
        made, it's always saved (`_save_made`): a name taken meanwhile gives
        the next free one, and the returned name says so."""
        self._refuse_taken(name=data.name, external_id=None, keep=None)
        self.usable()
        asked = [(column.label, column.type.value) for column in data.columns]
        signal = OpenBowerSignal(user_id=user_id, account_id=self.account_id, name=data.name)
        if dry_run:
            signal.columns = [{"key": "", "label": label, "type": kind} for label, kind in asked]
            return signal
        try:
            created = self.create_in_openbower(label=data.name, columns=asked)
        except SignalCreatedOddly as exc:
            raise SignalCreatedOddly(
                f"OpenBower made the signal, but {exc.reason}.", external_id=exc.external_id, label=exc.label
            ) from exc
        except SignalUnreachable as exc:
            raise SignalUnreachable(f"{exc} {next_step.if_there}") from exc
        except SignalAnsweredOddly as exc:
            raise SignalAnsweredOddly(f"{exc} {next_step.from_openbower}") from exc
        url = created.webhook_url
        signal.external_id = created.sheet.id
        signal.origin = origin_of(url)
        signal.columns = _dumped(created.sheet.columns)
        self._save_made(signal, url, next_step)
        return signal

    def _save_made(self, signal: OpenBowerSignal, url: str, next_step: NextStep) -> None:
        """A signal already made in OpenBower, saved here. Its name taken
        since the check (another tab, the CLI): saved under the next free
        one ("Hiring leads 2"), never left made but unsaved, where a retry
        would make a second. Anything else that refuses the save is said as
        made, with the caller's next step for a signal that's in OpenBower,
        its OpenBower id logged."""
        not_saved = f"{MADE_NOT_SAVED} {next_step.from_openbower}"
        typed = signal.name
        for number in range(2, _FREE_NAME_TRIES + 2):
            try:
                self.writes.create(signal, signal_secret(url))
                return
            except SignalRefused as exc:
                if exc.field != _NAME:
                    logger.warning("openbower: signal %s made, not saved (%s)", signal.external_id, exc.field)
                    raise SignalError(f"{exc} {not_saved}") from exc
                signal.name = _numbered(typed, number)
            except DatabaseError as exc:
                logger.warning("openbower: signal %s made, not saved (%s)", signal.external_id, type(exc).__name__)
                raise SignalError(not_saved) from exc
        logger.warning("openbower: signal %s made, not saved (no free name)", signal.external_id)
        raise SignalError(not_saved)

    def import_signal(
        self,
        *,
        user_id: str,
        data: OpenBowerSignalImport,
        dry_run: bool,
        read: builtins.list[SignalColumn] | None = None,
    ) -> OpenBowerSignal:
        """A signal saved by its webhook URL: its id from the URL's path, its
        columns read from OpenBower (or `read`, when the caller just read
        them). A dry run reads them and saves nothing.
        Refused (`SignalRefused`, naming the field) for a name taken, a signal
        already saved, a URL the policy refuses or OpenBower doesn't know."""
        url, external_id = self.check_import(data)
        columns = read if read is not None else self.read_columns(url)
        signal = OpenBowerSignal(
            user_id=user_id,
            account_id=self.account_id,
            name=data.name,
            external_id=external_id,
            origin=origin_of(url),
            columns=_dumped(columns),
        )
        if not dry_run:
            self.writes.create(signal, signal_secret(url))
        return signal

    def check_import(self, data: OpenBowerSignalImport) -> tuple[str, str]:
        """An import's checks, OpenBower not asked: the URL (never masked, one
        the policy takes, a signal's), its name not taken, the signal not
        saved already. The URL and the signal's OpenBower id."""
        url = self._checked_url(data.webhook_url)
        external_id = self.external_id_of(url)
        self._refuse_taken(name=data.name, external_id=external_id, keep=None)
        return url, external_id

    def saved_for(self, webhook_url: str) -> OpenBowerSignal | None:
        """The saved signal a webhook URL pushes to (by OpenBower's id, from
        the URL's path), or None when it isn't saved. The URL is checked as
        an import checks it."""
        return self.find_by_external_id(self.external_id_of(self._checked_url(webhook_url)))

    def free_name(self, name: str) -> str:
        """`name`, or the first numbered one no saved signal has (`Hiring
        leads 2`), so a name given by default never collides. All taken:
        `name`, which the save then refuses."""
        taken = set(
            OpenBowerSignal.objects.filter(account_id=self.account_id, name__startswith=name).values_list(
                "name", flat=True
            )
        )
        candidates = [name, *(_numbered(name, number) for number in range(2, _FREE_NAME_TRIES + 2))]
        return next((candidate for candidate in candidates if candidate not in taken), name)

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
            secret = signal_secret(url)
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
        OpenBower. With no check: deleting a saved signal goes through
        `watches.operations.resource_steps.ResourceDeleteOperation`, which
        locks it and refuses while a step sends to it; called directly, a
        step still pointing at it would fail every send."""
        self._assert_scope(signal)
        self.writes.delete(signal)

    # ── helpers ────────────────────────────────────────────────────────

    def _checked_url(self, url: str) -> str:
        """A webhook URL as typed, checked before OpenBower is asked: never
        a masked one (a read's stand-in is never sent back), and one the
        outbound policy takes."""
        if looks_redacted_url(url):
            raise SignalRefused(URL_MASKED, WEBHOOK_URL_FIELD)
        if reason := delivery_url_block_reason(url, policy=WEBHOOK_POLICY):
            raise SignalRefused(f"This server can't send to that address: {reason}.", WEBHOOK_URL_FIELD)
        return url

    def _refuse_taken(self, *, name: str, external_id: str | None, keep: str | None) -> None:
        """Refused when another saved signal has this name, or is this
        signal (`external_id`, OpenBower's id)."""
        if external_id is not None and (saved := self.find_by_external_id(external_id)) and str(saved.id) != keep:
            raise SignalRefused(f"This signal is already saved as {saved.name}.", WEBHOOK_URL_FIELD)
        others = OpenBowerSignal.objects.filter(account_id=self.account_id)
        if keep is not None:
            others = others.exclude(id=keep)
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


def _numbered(name: str, number: int) -> str:
    """`name` with ` <number>` after it, cut to fit the name's limit."""
    suffix = f" {number}"
    return name[: OPENBOWER_SIGNAL_NAME_MAX - len(suffix)].rstrip() + suffix


def _dumped(columns: builtins.list[SignalColumn]) -> builtins.list[dict[str, str]]:
    return [column.model_dump() for column in columns]
