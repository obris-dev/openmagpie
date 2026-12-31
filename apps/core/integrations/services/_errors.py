"""What a connection write or use answers when it can't be taken, and the
words for why a saved connection can't be used: what's wrong (the coded
409's `detail`, each client adding how to fix it), and the same with what to
enter (the 400 under a setting, where the form is the fix)."""

from __future__ import annotations

from collections.abc import Sequence

from openmagpie_schema.connection_kinds import CONNECTION_KINDS, kind_label
from openmagpie_schema.connection_refusals import ConnectionProblem
from openmagpie_schema.connections import (
    API_FIELD,
    ConnectionKind,
    ConnectionSettingsBase,
)

# Why a saved connection can't be used as it is (the 409's words).
KEY_UNUSABLE = "the saved {label} {secret} can't be used anymore"
ROW_INVALID = "the saved {label} connection isn't valid anymore"
NOT_CONNECTED = "{label} isn't connected to this account"
NO_LLM = "this account has no LLM connection to run it on"
ADDRESS_BLOCKED = "this server can't call {label}'s saved address now: {reason}"
KEY_NOT_ACCEPTED = "{label} didn't accept the saved {secret}: it may have been revoked, or not be allowed to {doing}"
_RECONNECT = ConnectionProblem.RECONNECT
# The same under the box on an edit, with what to enter there.
AT_LIMIT = "You have {limit} {label} connections, the most an account can keep. Delete one first."
NAME_NEEDED = "Enter a name."
NAME_TAKEN = 'Another {label} connection is named "{name}". Pick another name.'
NO_NAME = "{label} connections don't take a name. Leave it out."
NO_DEFAULT = "{label} connections don't have a default. Leave it out."
KEEP_A_DEFAULT = "This connection stays the default. To change that, make another connection the default."
DELETE_DEFAULT = "The default connection can't be deleted while you have others. Make another one the default first."
DEFAULT_TAKEN = "Another connection was made the default meanwhile. Reload and try again."
RECONNECT_KEY = "The saved {secret} can't be used anymore. Enter it again."
RECONNECT_ROW = "The saved connection isn't valid anymore. Enter its address and {secret} again."


def sentence(words: str) -> str:
    """One of the words above as a 409's `detail`: a sentence."""
    return words[:1].upper() + words[1:] + "."


class ConnectionRefused(ValueError):
    """A connection write that can't be taken, naming the `field` it's about
    (`kind`, or a setting by its own name, `api_key`), so the 400 puts it
    under it."""

    def __init__(self, message: str, field: str) -> None:
        super().__init__(message)
        self.field = field


class ConnectionGone(LookupError):
    """The connection an edit was writing to was deleted meanwhile (the
    view's 404); it isn't brought back."""


class ConnectionChanged(RuntimeError):
    """Another edit wrote the connection after this one read it (the view's
    409): refused, never merged over it."""

    def __init__(self, connection_id: str) -> None:
        super().__init__(f"connection {connection_id} changed while this edit was made: reload it and try again")


class ConnectionDeleteRefused(RuntimeError):
    """A delete the account's rules refuse as things are (the default, while
    others of its kind are left): the view's 409, its words saying what to
    do first."""


class ConnectionDefaultTaken(RuntimeError):
    """Another connection of the kind was made the default after this write
    read the account's (the view's 409): refused, never two defaults."""

    def __init__(self) -> None:
        super().__init__(DEFAULT_TAKEN)


class ConnectionNeeded(Exception):
    """A request needing the account's `kind` connection, which it can't
    use: why (`problem`), which connection (`connection_id`, None when
    there's none) and the settings to enter again (`fields`; all of the
    kind's when none are named). The coded 409 `ConnectionNeededResponse`
    (`integrations.api.connection_needed`); the message says what's
    wrong, each client how to fix it, so it names no command and no page."""

    def __init__(
        self,
        kind: ConnectionKind,
        words: str,
        *,
        problem: ConnectionProblem,
        connection_id: str | None = None,
        fields: Sequence[str] = (),
        settings: type[ConnectionSettingsBase] | None = None,
        blocked: str | None = None,
    ) -> None:
        cls = settings or CONNECTION_KINDS[kind].settings
        super().__init__(sentence(words))
        self.kind = kind
        self.problem = problem
        self.connection_id = connection_id
        # Why policy refuses its address, when that's what's wrong with it.
        self.blocked = blocked
        self.fields = tuple(fields) or ((cls.ADDRESS_FIELD, *cls.SECRET_FIELDS) if cls is not None else ())

    @classmethod
    def missing(cls, kind: ConnectionKind) -> ConnectionNeeded:
        return cls(kind, NOT_CONNECTED.format(label=kind_label(kind)), problem=ConnectionProblem.MISSING)

    @classmethod
    def no_llm(cls) -> ConnectionNeeded:
        """An LLM step's connection isn't there: the account has no LLM
        connection."""
        return cls(ConnectionKind.LLM, NO_LLM, problem=ConnectionProblem.MISSING)

    # A saved connection that can't be used, with its settings' model
    # (`settings`) when the row names one this server knows.

    @classmethod
    def key_unreadable(
        cls, kind: ConnectionKind, connection_id: str, settings: type[ConnectionSettingsBase] | None = None
    ) -> ConnectionNeeded:
        words = KEY_UNUSABLE.format(label=kind_label(kind), secret=CONNECTION_KINDS[kind].secret_words())
        secrets = settings.SECRET_FIELDS if settings is not None else ()
        return cls(kind, words, problem=_RECONNECT, connection_id=connection_id, fields=secrets, settings=settings)

    @classmethod
    def row_stale(
        cls, kind: ConnectionKind, connection_id: str, settings: type[ConnectionSettingsBase] | None = None
    ) -> ConnectionNeeded:
        # Any of its settings can be what today's checks refuse: all of them (but the API it speaks).
        words = ROW_INVALID.format(label=kind_label(kind))
        fields = tuple(name for name in settings.model_fields if name != API_FIELD) if settings is not None else ()
        return cls(kind, words, problem=_RECONNECT, connection_id=connection_id, fields=fields, settings=settings)

    @classmethod
    def address_blocked(
        cls, kind: ConnectionKind, connection_id: str, reason: str, settings: type[ConnectionSettingsBase] | None = None
    ) -> ConnectionNeeded:
        words = ADDRESS_BLOCKED.format(label=kind_label(kind), reason=reason)
        return cls(kind, words, problem=_RECONNECT, connection_id=connection_id, settings=settings, blocked=reason)

    @classmethod
    def key_not_accepted(cls, kind: ConnectionKind, connection_id: str, *, doing: str) -> ConnectionNeeded:
        """The service refused the saved key (revoked, or not allowed what
        the caller was `doing`, "create signals"): only known by calling it.
        Only a kind of one settings model calls its service this way."""
        settings = CONNECTION_KINDS[kind].settings
        if settings is None:
            raise ValueError(f"key_not_accepted needs a kind of one settings model, not {kind!r}")
        words = KEY_NOT_ACCEPTED.format(label=kind_label(kind), secret=settings.secret_words(), doing=doing)
        return cls(kind, words, problem=_RECONNECT, connection_id=connection_id, fields=settings.SECRET_FIELDS)
