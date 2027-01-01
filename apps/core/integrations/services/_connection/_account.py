"""An edit stays on the account at its service its connection already is
(a Slack workspace): a check of new settings that reached another is
refused under the kind's secret, for every kind whose report names one
(`service_id()`); a kind whose report names none is never refused."""

from __future__ import annotations

from openmagpie_schema.connection_checks import ConnectionCheckResponse
from openmagpie_schema.connection_kinds import CONNECTION_KINDS
from openmagpie_schema.connections import ConnectionSettingsBase

from ...models import Connection
from ._report import report_of

ANOTHER_ACCOUNT = "This {secret} is for another {account} ({name}). Add it as a new {label} connection."


def saved_service_id(connection: Connection | None) -> str | None:
    """Which of its service's accounts a saved connection is, as its report
    says (a Slack workspace's id); None for a new one, or with no report."""
    report = report_of(connection) if connection is not None else None
    return report.service_id() if report is not None else None


def held_to_its_account(
    answer: ConnectionCheckResponse, settings: ConnectionSettingsBase, prior: Connection | None
) -> ConnectionCheckResponse:
    """`answer`, refused when it reached another account at its service than
    `prior` is (None: a new connection, held to none); a failed answer, or
    one that names no account, as it is."""
    saved = saved_service_id(prior)
    reached = answer.service_id()
    if not answer.ok or saved is None or reached is None or reached == saved:
        return answer
    spec = CONNECTION_KINDS[settings.KIND]
    if spec.account_noun is None:
        raise ValueError(f"{settings.KIND} connections name an account: set account_noun in CONNECTION_KINDS")
    words = ANOTHER_ACCOUNT.format(
        secret=settings.secret_words(),
        account=spec.account_noun,
        name=answer.service_name() or reached,
        label=spec.label,
    )
    return answer.model_copy(update={"ok": False, "error": words, "field": settings.SECRET_FIELDS[0]})
