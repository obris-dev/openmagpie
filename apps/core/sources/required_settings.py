"""Server settings (and other setup) a connector needs before its sources can poll.

A connector declares them as `required_settings`, a map of setting name to a
short note on where the value comes from (documented on the `Connector` Protocol;
`BaseConnector` defaults it to none). Feed writes refuse a source whose
connector is missing one, and the poller refuses to poll it, both with the same
message (`refusal`): how to set it and get the server to load it, which each
settings profile words as `ENV_RELOAD_HINT`, since a running server reads its
environment only at start.
"""

import logging
from typing import TYPE_CHECKING, Any

from django.conf import settings

logger = logging.getLogger("sources")

if TYPE_CHECKING:
    # Type-only: the connectors package imports the connectors, which import this.
    from sources.connectors.base import Connector


def missing_settings(connector: "Connector[Any]") -> dict[str, str]:
    """The connector's required settings that are empty on this server, each
    with its where-to-get-it note. `getattr` because the attribute is optional on
    the Protocol: a plugin connector that doesn't subclass BaseConnector may omit it."""
    required: dict[str, str] = getattr(connector, "required_settings", None) or {}
    return {name: note for name, note in required.items() if not getattr(settings, name, "")}


def refusal(kind: str, connector: "Connector[Any]") -> str | None:
    """Why a `kind` source can't be used on this server, naming every missing
    setting, or None when nothing is missing. The one message feed writes and the
    poll both give."""
    missing = missing_settings(connector)
    if not missing:
        return None
    return " ".join(missing_setting_message(kind, name, note) for name, note in missing.items())


def setup_problem(kind: str, connector: "Connector[Any]") -> str | None:
    """Why a `kind` can't be used yet, or None when it's ready: a missing
    required setting, or the connector's own `setup_problem()` (optional on the
    Protocol, defaulted by BaseConnector) for setup that one setting can't
    express, such as X's sign-in cookies. The one readiness rule: feed writes,
    the poll and `GET /v1/source-kinds` all ask this."""
    if message := refusal(kind, connector):
        return message
    check = getattr(connector, "setup_problem", None)
    if not callable(check):
        return None
    try:
        problem = check()
    except Exception:
        # A plugin's own check is code we don't control: one that breaks makes
        # its kind not ready (logged), never a failed write or kinds list.
        logger.exception("source kind %s: setup_problem() raised", kind)
        return f"{kind} sources can't be checked on this server right now; see the server log."
    # Only words count as a problem: a hook that answers anything else is ready.
    return problem if isinstance(problem, str) and problem else None


def missing_setting_message(kind: str, name: str, note: str) -> str:
    return f"{kind} sources need {name} ({note}). {settings.ENV_RELOAD_HINT.format(name=name)}"
