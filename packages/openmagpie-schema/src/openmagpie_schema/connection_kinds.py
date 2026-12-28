"""Every connection kind in one table (`CONNECTION_KINDS`): its name in
messages and the settings model its settings are checked against, one per
kind or, for a kind that speaks several APIs, the one its settings name
(`api`)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .connections import (
    API_FIELD,
    ConnectionKind,
    ConnectionSettingsBase,
    LLMApi,
    OpenAICompatSettings,
    OpenBowerSettings,
)


@dataclass(frozen=True)
class ConnectionKindSpec:
    """A kind's name in messages and its settings: one model (`settings`), or
    one per API it can speak (`apis`, picked by the settings' `api`).
    `several`: an account keeps several of the kind, each named, one of them
    its default; else one, with no name."""

    label: str
    settings: type[ConnectionSettingsBase] | None = None
    apis: Mapping[str, type[ConnectionSettingsBase]] = field(default_factory=dict)
    several: bool = False

    def classes(self) -> tuple[type[ConnectionSettingsBase], ...]:  # every model the kind's settings can be
        return (self.settings,) if self.settings is not None else tuple(self.apis.values())


CONNECTION_KINDS: dict[ConnectionKind, ConnectionKindSpec] = {
    ConnectionKind.OPENBOWER: ConnectionKindSpec("OpenBower", settings=OpenBowerSettings),
    ConnectionKind.LLM: ConnectionKindSpec(
        "LLM", apis={LLMApi.OPENAI_COMPAT.value: OpenAICompatSettings}, several=True
    ),
}


class UnknownApiError(ValueError):
    """Settings naming no API their kind speaks (under `api`)."""

    field = API_FIELD


def kind_label(kind: ConnectionKind) -> str:
    return CONNECTION_KINDS[kind].label


def keeps_several(kind: ConnectionKind) -> bool:
    """Whether an account keeps several connections of `kind` (named, one the default)."""
    return CONNECTION_KINDS[kind].several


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
