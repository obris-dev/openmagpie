"""Test helpers: a connection, or a saved OpenBower signal, written as stored
(its secrets in the vault), bypassing the service's checks and OpenBower;
the connection check faked; and the bodies the connection tests send."""

from __future__ import annotations

import json
from typing import Any
from unittest import mock

import ulid

from openmagpie_schema.connection_checks import ConnectionCheckResponse, LLMCheckResponse, SlackCheckResponse
from openmagpie_schema.slack import SLACK_API_URL
from vault.services import SecretService

from .models import Connection, OpenBowerSignal
from .openbower.services.signals import SECRET_OWNER_KIND as SIGNAL_OWNER_KIND
from .openbower.services.signals import origin_of, signal_secret
from .services import SECRET_OWNER_KIND

OPENBOWER_SERVER = "https://openbower.example.com"
OPENBOWER_KEY = "obw_live_secret"
CHECK_OK = ConnectionCheckResponse(ok=True)
# An LLM's check, listing the models it serves.
LLM_CHECK_OK = LLMCheckResponse(ok=True, models=["m1", "m2"])
# A Slack connection's made-up bot token, and its check reaching the Acme workspace.
SLACK_TOKEN = "xoxb-test-token"
SLACK_CHECK_OK = SlackCheckResponse(ok=True, answered=True, workspace="Acme", workspace_id="T1")
# What a check that keeps a report runs, for a test patching it its own way.
REPORT_CHECK = "integrations.services._connection._report.ConnectionCheckOperation"


def openbower_body(server: str = OPENBOWER_SERVER, key: str = OPENBOWER_KEY, **extra: Any) -> dict[str, Any]:
    """An OpenBower connection's create or edit body."""
    return {"kind": "openbower", "settings": {"server_url": server, "api_key": key}, **extra}


def llm_body(url: str = "http://ollama.test:11434/v1", key: str = "", name: str = "ollama") -> dict[str, Any]:
    """An LLM connection's create or edit body."""
    return {
        "kind": "llm",
        "name": name,
        "settings": {"api": "openai_compat", "base_url": url, "api_key": key, "default_model": "m1"},
    }


def slack_body(token: str = SLACK_TOKEN, **extra: Any) -> dict[str, Any]:
    """A Slack connection's create or edit body."""
    return {"kind": "slack", "settings": {"bot_token": token}, **extra}


def with_check(answer: ConnectionCheckResponse):
    """The connection check's operation faked: `check.call_args.args[0]` is
    the settings it was built with; `check.assert_not_called()`, no check ran;
    its `suggest_fix` returns the answer it's given (`check.return_value.suggest_fix`)."""
    operation = mock.MagicMock()
    operation.return_value.run.return_value = answer
    operation.return_value.suggest_fix.side_effect = lambda given: given
    return mock.patch("integrations.services._connection._service.ConnectionCheckOperation", operation)


def with_report_check(answer: ConnectionCheckResponse):
    """The check that keeps a connection's report faked (Check now, the
    background pass, `engine_status`): `check.call_count`, how many
    ran; `check.assert_not_called()`, none."""
    operation = mock.MagicMock()
    operation.return_value.run.return_value = answer
    return mock.patch(REPORT_CHECK, operation)


def stored_connection(
    *, account_id: str, settings: dict[str, Any], secrets: dict[str, str], kind: str = "openbower", user_id: str = "u"
) -> Connection:
    connection = Connection(id=str(ulid.ulid()), user_id=user_id, account_id=account_id, kind=kind, settings=settings)
    connection.secret_id = SecretService(account_id=account_id).create(
        json.dumps(secrets), user_id=user_id, owner_kind=SECRET_OWNER_KIND, owner_id=str(connection.id)
    )
    connection.save(force_insert=True)
    return connection


def stored_slack_connection(account_id: str) -> Connection:
    """A saved Slack connection of the account, at Slack's own address with `SLACK_TOKEN`."""
    return stored_connection(
        account_id=account_id, kind="slack", settings={"api_url": SLACK_API_URL}, secrets={"bot_token": SLACK_TOKEN}
    )


def stored_signal(
    *, account_id: str, name: str, url: str, columns: list[dict[str, Any]] | None = None, user_id: str = "u"
) -> OpenBowerSignal:
    """A saved signal sending to `url`, its columns as OpenBower lists them
    (`{"key", "label", "type"}`)."""
    signal = OpenBowerSignal(
        id=str(ulid.ulid()),
        user_id=user_id,
        account_id=account_id,
        name=name,
        external_id=str(ulid.ulid()),
        origin=origin_of(url),
        columns=columns or [],
    )
    signal.secret_id = SecretService(account_id=account_id).create(
        signal_secret(url), user_id=user_id, owner_kind=SIGNAL_OWNER_KIND, owner_id=str(signal.id)
    )
    signal.save(force_insert=True)
    return signal
