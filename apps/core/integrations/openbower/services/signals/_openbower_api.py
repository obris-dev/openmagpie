"""What OpenBower says of a signal (`OpenBowerAPIMixin`, on
`OpenBowerSignalService`): creating one with the account's OpenBower
connection, and reading an existing one from its webhook URL (no connection
needed) and matching its columns to item fields. Every refusal comes back
translated: a connection that can't be used as `ConnectionNeeded`, anything
else as a `SignalError` (`SignalUnreachable` / `SignalAnsweredOddly` when
OpenBower is at fault), naming `webhook_url` when it's about the URL: a URL
that answers, but not as a signal, is the URL's fault, not OpenBower's. The
key is never logged or answered with."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

from common.delivery_policy import delivery_url_block_reason
from common.outbound_policy import WEBHOOK_POLICY
from integrations.services import ConnectionNeeded, ConnectionService
from openmagpie_schema.connections import ConnectionKind, OpenBowerSettings
from openmagpie_schema.openbower import OPENBOWER_EXTERNAL_ID_MAX

from ... import exceptions
from ...columns import DerivedColumn, SignalMatch, match
from ...exceptions import SignalAnsweredOddly, SignalCreatedOddly, SignalError, SignalUnreachable
from ..client import CreatedSignal, OpenBowerClient, SignalColumn

_OPENBOWER = ConnectionKind.OPENBOWER
# What the one create call says happened; each caller adds its own next
# step (`create`: if it's there, import it).
# Settings' next step for a signal that may be, or is, in OpenBower.
IMPORT_IF_THERE = "If it's there, import it."
IMPORT_FROM_OPENBOWER = "Import it from OpenBower."


@dataclass(frozen=True)
class NextStep:
    """What a create's caller says to do with a signal OpenBower may have
    made: when it didn't answer (`if_there`), and when it answered with
    something this server can't read (`from_openbower`)."""

    if_there: str
    from_openbower: str


# Settings' next step: import the signal by its URL.
IMPORT_NEXT = NextStep(if_there=IMPORT_IF_THERE, from_openbower=IMPORT_FROM_OPENBOWER)
# A create OpenBower didn't answer may still have made the signal there.
CHECK_BEFORE_RETRY = "It may have made the signal anyway: check OpenBower before trying again."
# A create OpenBower answered with something this server can't read.
MADE_UNREAD = "OpenBower made the signal but didn't send back what's needed to use it."
NOT_A_SIGNAL_URL = "This isn't a signal's webhook URL. Copy it from the signal's Webhook tab in OpenBower."
# The setting a refusal of an existing signal names (its words: the schema's
# OPENBOWER_SIGNAL_FIELD_WORDS); a message never starts with it.
WEBHOOK_URL_FIELD = "webhook_url"


class OpenBowerAPIMixin:
    """The calls to OpenBower, for a service bound to `account_id`."""

    account_id: str

    @cached_property
    def connections(self) -> ConnectionService:
        return ConnectionService(account_id=self.account_id)

    def usable(self) -> tuple[str, OpenBowerSettings]:
        """The account's OpenBower connection: its id, and its settings with
        the key opened from the vault (`ConnectionService.usable`, refused
        with `ConnectionNeeded`), without calling OpenBower. Opened once per
        service (a preview's check and the create share it). A key OpenBower
        has revoked is only known by calling it (`create` says so)."""
        return self._usable

    @cached_property
    def _usable(self) -> tuple[str, OpenBowerSettings]:
        usable = self.connections.usable(_OPENBOWER)
        connection_id, settings = usable.connection_id, usable.settings
        if not isinstance(settings, OpenBowerSettings):
            raise TypeError(f"connection {connection_id} is {settings.KIND}, not an OpenBower one")
        return connection_id, settings

    def create_in_openbower(self, *, label: str, columns: list[tuple[str, str]]) -> CreatedSignal:
        """A new signal in OpenBower with these `(label, type)` columns, made
        with the account's connection, its answer checked as an import checks
        a URL: the webhook URL is that signal's, and one this server may send
        to (else `SignalCreatedOddly`, the signal made). Every refusal
        translated: a connection that can't be used as `ConnectionNeeded`; no
        answer, or one this server can't read, as a 502 saying the signal may
        exist there. Each says what happened; the caller adds what to do."""
        connection_id, openbower = self.usable()  # its address checked there
        server = openbower.server_url
        try:
            created = OpenBowerClient(server_url=server, api_key=openbower.api_key).create_signal(
                label=label, columns=columns
            )
        except exceptions.InvalidAddress as exc:
            # A saved address the HTTP client won't call: the row needs entering again.
            raise ConnectionNeeded.row_stale(_OPENBOWER, connection_id) from exc
        except exceptions.AddressBlocked as exc:
            # The saved address resolves somewhere blocked now: the same
            # refusal as the preflight's, for the address saved.
            raise ConnectionNeeded.address_blocked(_OPENBOWER, connection_id, str(exc)) from exc
        except exceptions.KeyRefused as exc:
            # The saved key, not this request: revoked, expired, or not allowed
            # to create signals.
            raise ConnectionNeeded.key_not_accepted(_OPENBOWER, connection_id, doing="create signals") from exc
        except exceptions.Unreachable as exc:
            # No answer, or a failure, may still have made it: a retry could
            # make a second one, so the person is sent to look first.
            said = "didn't answer" if exc.status is None else f"answered with an error ({exc.status})"
            raise SignalUnreachable(f"OpenBower {said}. {CHECK_BEFORE_RETRY}") from exc
        except exceptions.Refused as exc:
            raise SignalError(f"OpenBower refused the signal ({exc.status}): {exc.detail}") from exc
        except exceptions.AnsweredOddly as exc:
            raise SignalAnsweredOddly(MADE_UNREAD) from exc
        sheet = created.sheet
        if OpenBowerClient.Global.external_id_of(created.webhook_url) != sheet.id:
            raise SignalCreatedOddly("its webhook URL isn't that signal's", external_id=sheet.id, label=sheet.label)
        if reason := delivery_url_block_reason(created.webhook_url, policy=WEBHOOK_POLICY):
            raise SignalCreatedOddly(
                f"this server can't send to its webhook URL: {reason}", external_id=sheet.id, label=sheet.label
            )
        return created

    def external_id_of(self, webhook_url: str) -> str:
        """The signal a webhook URL pushes to, from its path. One longer than
        a saved signal keeps isn't OpenBower's (its own are 26)."""
        external_id = OpenBowerClient.Global.external_id_of(webhook_url)
        if external_id is None or len(external_id) > OPENBOWER_EXTERNAL_ID_MAX:
            raise SignalError(NOT_A_SIGNAL_URL, field=WEBHOOK_URL_FIELD)
        return external_id

    def read_columns(self, webhook_url: str) -> list[SignalColumn]:
        """The signal's pushable columns, from its webhook URL (the client
        applies the outbound policy)."""
        try:
            return OpenBowerClient.Global.read_columns(webhook_url)
        except exceptions.AddressBlocked as exc:
            raise SignalError(f"This server can't send to that address: {exc}.", field=WEBHOOK_URL_FIELD) from exc
        except exceptions.InvalidAddress as exc:
            raise SignalError("This server can't call that address.", field=WEBHOOK_URL_FIELD) from exc
        except exceptions.Unreachable as exc:
            if exc.status is None:
                raise SignalUnreachable(f"OpenBower didn't answer at the webhook URL ({exc.reason}).") from exc
            raise SignalUnreachable(
                f"OpenBower couldn't answer at the webhook URL ({exc.status}). Try again later."
            ) from exc
        except exceptions.Refused as exc:
            if exc.gone:
                raise SignalError(
                    f"OpenBower refused the webhook URL ({exc.status}). Copy the signal's current URL from its "
                    "Webhook tab in OpenBower: a rotated one stops working.",
                    field=WEBHOOK_URL_FIELD,
                ) from exc
            raise SignalError(f"OpenBower refused the webhook URL ({exc.status}).", field=WEBHOOK_URL_FIELD) from exc
        except exceptions.AnsweredOddly as exc:
            # The URL answered, but not as a signal (another site, a page,
            # more columns than a signal keeps): the URL is what's wrong, so
            # it's said under its box; retrying wouldn't help.
            raise SignalError(NOT_A_SIGNAL_URL, field=WEBHOOK_URL_FIELD) from exc

    def matched(self, read: list[SignalColumn], columns: list[DerivedColumn], *, every_field: bool) -> SignalMatch:
        """An existing signal's columns (`read`, `read_columns`'), matched to
        `columns`' item fields; refused when no column takes any field, or,
        when `every_field` (the request named them outright), when a field
        has no column to take it (it would never be sent)."""
        matched = match(read, [(c.field, c.label, c.type) for c in columns])
        if not matched.column_map:
            raise SignalError(
                "none of the signal's columns matches an item field by name, so no row would carry a value"
            )
        if every_field and matched.unmatched_fields:
            raise SignalError(
                f"no column of the signal takes {', '.join(matched.unmatched_fields)}; "
                "add a column with that name in OpenBower, or leave the field out"
            )
        return matched
