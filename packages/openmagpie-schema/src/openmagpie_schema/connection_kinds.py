"""Every connection kind in one table (`CONNECTION_KINDS`): its name in
messages, the settings model its settings are checked against, one per
kind or, for a kind that speaks several APIs, the one its settings name
(`api`), how many an account keeps (`ConnectionCardinality`), what its
service's report is kept as (`connection_reports`), and which outbound rules
its address follows (`ConnectionOutbound`), and what its check answers
(`connection_checks`)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from .connection_checks import ConnectionCheckResponse, LLMCheckResponse, SlackCheckResponse
from .connection_reports import ConnectionReport, LLMReport, SlackReport
from .connections import (
    API_FIELD,
    ConnectionKind,
    ConnectionSettingsBase,
    LLMApi,
    OpenAICompatSettings,
    OpenBowerSettings,
)
from .slack import SlackSettings
from .watch_enums import ActionResourceKind


class ConnectionCardinality(StrEnum):
    """How many connections of a kind an account keeps: one, with no name
    (`ONE`); several, each named, a step always saying which (`SEVERAL`);
    or several, each named, one of them the default a step that names none
    runs on (`SEVERAL_WITH_DEFAULT`)."""

    ONE = "one"
    SEVERAL = "several"
    SEVERAL_WITH_DEFAULT = "several_with_default"


class ConnectionOutbound(StrEnum):
    """Which of the server's outbound rules a kind's address follows: the
    webhook rules, which keep calls off the server's own network (`WEBHOOK`),
    or the LLM's (`LLM`: `LLM_BLOCK_PRIVATE_IPS`, so a self-hosted server's
    local LLM is reachable)."""

    WEBHOOK = "webhook"
    LLM = "llm"


@dataclass(frozen=True)
class ConnectionKindSpec:
    """A kind's name in messages and its settings: one model (`settings`), or
    one per API it can speak (`apis`, picked by the settings' `api`); and how
    many an account keeps (`cardinality`), at most `limit` when it keeps
    several (None: no limit); and what the server keeps of what each one's
    service last reported (`report`: its class; None, nothing kept), checked
    in the background for a client to show without calling it; and the
    resource kind a step names one as (`step_resource`; None: no step uses
    the kind); and the outbound rules its address follows (`outbound`);
    and the class its check answers (`check_result`); and, for a kind whose
    report names which of its service's accounts one is, what that account
    is called (`account_noun`: a Slack workspace)."""

    label: str
    settings: type[ConnectionSettingsBase] | None = None
    apis: Mapping[str, type[ConnectionSettingsBase]] = field(default_factory=dict)
    cardinality: ConnectionCardinality = ConnectionCardinality.ONE
    limit: int | None = None
    report: type[ConnectionReport] | None = None
    step_resource: ActionResourceKind | None = None
    outbound: ConnectionOutbound = ConnectionOutbound.WEBHOOK
    check_result: type[ConnectionCheckResponse] = ConnectionCheckResponse
    account_noun: str | None = None

    def classes(self) -> tuple[type[ConnectionSettingsBase], ...]:  # every model the kind's settings can be
        return (self.settings,) if self.settings is not None else tuple(self.apis.values())

    def secret_words(self) -> str:
        """Its secret as a person names it (every API of a kind names it alike)."""
        return self.classes()[0].secret_words()


# The most of one kind an account keeps, for a kind kept several of.
CONNECTIONS_PER_KIND_MAX = 20

CONNECTION_KINDS: dict[ConnectionKind, ConnectionKindSpec] = {
    ConnectionKind.OPENBOWER: ConnectionKindSpec("OpenBower", settings=OpenBowerSettings),
    ConnectionKind.LLM: ConnectionKindSpec(
        "LLM",
        apis={LLMApi.OPENAI_COMPAT.value: OpenAICompatSettings},
        cardinality=ConnectionCardinality.SEVERAL_WITH_DEFAULT,
        limit=CONNECTIONS_PER_KIND_MAX,
        report=LLMReport,
        step_resource=ActionResourceKind.LLM_CONNECTION,
        outbound=ConnectionOutbound.LLM,
        check_result=LLMCheckResponse,
    ),
    ConnectionKind.SLACK: ConnectionKindSpec(
        "Slack",
        settings=SlackSettings,
        cardinality=ConnectionCardinality.SEVERAL,
        limit=CONNECTIONS_PER_KIND_MAX,
        report=SlackReport,
        check_result=SlackCheckResponse,
        step_resource=ActionResourceKind.SLACK_CONNECTION,
        account_noun="workspace",
    ),
}


class UnknownApiError(ValueError):
    """Settings naming no API their kind speaks (under `api`)."""

    field = API_FIELD


def kind_label(kind: ConnectionKind) -> str:
    return CONNECTION_KINDS[kind].label


def keeps_several(kind: ConnectionKind) -> bool:
    """Whether an account keeps several connections of `kind`, each named."""
    return CONNECTION_KINDS[kind].cardinality != ConnectionCardinality.ONE


def keeps_report(kind: ConnectionKind) -> bool:
    """Whether the server keeps what each of `kind`'s connections' service last reported."""
    return CONNECTION_KINDS[kind].report is not None


class NoReportError(ValueError):
    """A report asked of a kind that keeps none (`report` unset in `CONNECTION_KINDS`)."""


def report_class(kind: ConnectionKind) -> type[ConnectionReport]:
    """The model a kind's report is kept as; `NoReportError` for one that keeps none."""
    report = CONNECTION_KINDS[kind].report
    if report is None:
        raise NoReportError(f"{kind} connections keep no report")
    return report


def kind_limit(kind: ConnectionKind) -> int | None:
    """The most connections of `kind` an account keeps, or None for no limit."""
    return CONNECTION_KINDS[kind].limit


def step_resource_kind(kind: ConnectionKind) -> ActionResourceKind | None:
    """The resource kind a step names a `kind` connection as, or None when no step uses the kind."""
    return CONNECTION_KINDS[kind].step_resource


def check_result_class(kind: ConnectionKind | str) -> type[ConnectionCheckResponse]:
    """The class `kind`'s check answers; the base for a kind this version doesn't know."""
    try:
        return CONNECTION_KINDS[ConnectionKind(kind)].check_result
    except ValueError:
        return ConnectionCheckResponse


def keeps_a_default(kind: ConnectionKind) -> bool:
    """Whether one of the account's connections of `kind` is the default."""
    return CONNECTION_KINDS[kind].cardinality == ConnectionCardinality.SEVERAL_WITH_DEFAULT


def settings_class(kind: ConnectionKind, settings: Mapping[str, Any] | None = None) -> type[ConnectionSettingsBase]:
    """The model `kind`'s settings are checked against: the kind's own, or the one
    for the API they name (`api`); `UnknownApiError` when they name none it speaks."""
    spec = CONNECTION_KINDS[kind]
    if spec.settings is not None:
        return spec.settings
    api = (settings or {}).get(API_FIELD)
    if not isinstance(api, str) or api not in spec.apis:
        raise UnknownApiError(f"pick the API it speaks: {', '.join(spec.apis)}")
    return spec.apis[api]
