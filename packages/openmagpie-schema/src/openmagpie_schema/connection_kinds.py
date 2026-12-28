"""Every connection kind in one table (`CONNECTION_KINDS`): its name in
messages, the settings model its settings are checked against, one per
kind or, for a kind that speaks several APIs, the one its settings name
(`api`), and how many an account keeps (`ConnectionCardinality`)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from .connections import (
    API_FIELD,
    ConnectionKind,
    ConnectionSettingsBase,
    LLMApi,
    OpenAICompatSettings,
    OpenBowerSettings,
)


class ConnectionCardinality(StrEnum):
    """How many connections of a kind an account keeps: one, with no name
    (`ONE`); several, each named, a step always saying which (`SEVERAL`);
    or several, each named, one of them the default a step that names none
    runs on (`SEVERAL_WITH_DEFAULT`)."""

    ONE = "one"
    SEVERAL = "several"
    SEVERAL_WITH_DEFAULT = "several_with_default"


@dataclass(frozen=True)
class ConnectionKindSpec:
    """A kind's name in messages and its settings: one model (`settings`), or
    one per API it can speak (`apis`, picked by the settings' `api`); and how
    many an account keeps (`cardinality`), at most `limit` when it keeps
    several (None: no limit)."""

    label: str
    settings: type[ConnectionSettingsBase] | None = None
    apis: Mapping[str, type[ConnectionSettingsBase]] = field(default_factory=dict)
    cardinality: ConnectionCardinality = ConnectionCardinality.ONE
    limit: int | None = None

    def classes(self) -> tuple[type[ConnectionSettingsBase], ...]:  # every model the kind's settings can be
        return (self.settings,) if self.settings is not None else tuple(self.apis.values())


CONNECTION_KINDS: dict[ConnectionKind, ConnectionKindSpec] = {
    ConnectionKind.OPENBOWER: ConnectionKindSpec("OpenBower", settings=OpenBowerSettings),
    ConnectionKind.LLM: ConnectionKindSpec(
        "LLM",
        apis={LLMApi.OPENAI_COMPAT.value: OpenAICompatSettings},
        cardinality=ConnectionCardinality.SEVERAL_WITH_DEFAULT,
        limit=20,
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


def kind_limit(kind: ConnectionKind) -> int | None:
    """The most connections of `kind` an account keeps, or None for no limit."""
    return CONNECTION_KINDS[kind].limit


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
