"""A resource's delete refused while steps use it (`ActionResourceKind`: a
saved webhook, a saved OpenBower signal, an LLM or a Slack connection): the
409 its delete answers, the Used by shape with the resource kind and its code
(`ResourceInUseCode`, one per resource kind, which a client matches)."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Self

from pydantic import Field, model_validator

from .resources import ResourceUsedByResponse
from .watch_enums import ActionResourceKind


class ResourceInUseCode(StrEnum):
    """The code each resource kind's refused delete answers with: the kind
    and `_in_use`. None starts with `connection_`, which a
    `ConnectionNeededResponse`'s code does."""

    WEBHOOK = "webhook_in_use"
    OPENBOWER_SIGNAL = "openbower_signal_in_use"
    LLM_CONNECTION = "llm_connection_in_use"
    SLACK_CONNECTION = "slack_connection_in_use"


def in_use_code(kind: ActionResourceKind) -> ResourceInUseCode:
    """The code `kind`'s refused delete answers with."""
    return ResourceInUseCode(f"{kind}_in_use")


# Every resource kind has its code, and every code is a resource kind's.
if {in_use_code(kind) for kind in ActionResourceKind} != set(ResourceInUseCode):
    raise RuntimeError("ResourceInUseCode must hold one code per ActionResourceKind")


class ResourceInUseResponse(ResourceUsedByResponse):
    """A resource's delete (`DELETE /v1/webhooks/{id}`, `/v1/openbower/signals/{id}`,
    `/v1/connections/{id}`) refused (409) while steps use it: the newest few
    watches they're in (`next_cursor` reads the rest from its `used-by`),
    which resource kind it is (`resource_kind`: a kind a newer server adds
    reads as its plain name), its code (`error`, the kind's, filled in from
    it when left out) and what to do first (`detail`)."""

    resource_kind: ActionResourceKind | str = Field(union_mode="left_to_right")
    error: ResourceInUseCode | str = Field(union_mode="left_to_right")
    detail: str

    @model_validator(mode="before")
    @classmethod
    def _code_of_the_kind(cls, data: Any) -> Any:
        if isinstance(data, dict) and "error" not in data and data.get("resource_kind") in set(ActionResourceKind):
            return {**data, "error": in_use_code(ActionResourceKind(data["resource_kind"]))}
        return data

    @model_validator(mode="after")
    def _code_is_the_kinds(self) -> Self:
        if isinstance(self.resource_kind, ActionResourceKind) and self.error != in_use_code(self.resource_kind):
            code = in_use_code(self.resource_kind)
            raise ValueError(f"a {self.resource_kind} refusal's code is {code}, not {self.error}")
        return self


def in_use_response(kind: ActionResourceKind, used: ResourceUsedByResponse, detail: str) -> ResourceInUseResponse:
    """`kind`'s in-use refusal: `used` (who uses it) with `detail`, what to do first."""
    return ResourceInUseResponse.model_validate({**used.model_dump(), "resource_kind": kind, "detail": detail})
