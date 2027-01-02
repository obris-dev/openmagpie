"""A saved Slack connection read for a call through it (`slack_settings`):
its API address and bot token, read now, for a post (`SlackPost`) and for
naming a step's channel or person (`SlackNamesOperation`) alike. Why it can't
be called through is a `SlackConnectionUnavailable`, logged by connection."""

from __future__ import annotations

import logging
from enum import StrEnum

from openmagpie_schema.connection_refusals import ConnectionProblem
from openmagpie_schema.connections import ConnectionKind
from openmagpie_schema.slack import SlackSettings

from ...services import ConnectionNeeded, ConnectionService

logger = logging.getLogger("integrations.slack")


class UnavailableReason(StrEnum):
    """Why a saved Slack connection can't be called through."""

    CONNECTION_GONE = "connection_gone"  # not the account's Slack connection (never was, or deleted)
    ADDRESS_BLOCKED = "address_blocked"  # its API address is one this server's policy doesn't call
    CONNECTION_UNUSABLE = "connection_unusable"  # its token can't be read, or its row isn't today's shape


class SlackConnectionUnavailable(Exception):
    """A Slack connection that can't be called through; `reason` says why."""

    def __init__(self, reason: UnavailableReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


def slack_settings(account_id: str, connection_id: str) -> SlackSettings:
    """Slack connection `connection_id` of the account, with its bot token,
    read now. Raises `SlackConnectionUnavailable` when it isn't one of the
    account's or can't be used as saved."""
    if not account_id:
        raise ValueError("a Slack connection is read for an account_id")
    try:
        usable = ConnectionService(account_id=account_id).usable_named(ConnectionKind.SLACK, connection_id)
    except ConnectionNeeded as exc:
        reason = _reason_of(exc)
        logger.warning("slack connection=%s can't be called through: %s", connection_id, reason.value)
        raise SlackConnectionUnavailable(reason) from exc
    settings = usable.settings
    if not isinstance(settings, SlackSettings):
        raise ValueError(f"a Slack connection read as {type(settings).__name__}")
    return settings


def _reason_of(exc: ConnectionNeeded) -> UnavailableReason:
    if exc.problem == ConnectionProblem.MISSING:
        return UnavailableReason.CONNECTION_GONE
    if exc.problem != ConnectionProblem.RECONNECT:
        raise ValueError(f"no reason for a Slack connection that's {exc.problem!r}")
    return UnavailableReason.ADDRESS_BLOCKED if exc.blocked else UnavailableReason.CONNECTION_UNUSABLE
