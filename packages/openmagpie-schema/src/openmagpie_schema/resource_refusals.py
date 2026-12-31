"""Each resource kind's in-use refusal (`ActionResourceKind`): the 409 its
delete answers while steps use it, a `ResourceUsedByResponse` with its own
code."""

from __future__ import annotations

from .connection_refusals import LLMConnectionInUseResponse, SlackConnectionInUseResponse
from .openbower import OpenBowerSignalInUseResponse
from .resources import ResourceUsedByResponse
from .watch_enums import ActionResourceKind
from .webhooks import WebhookInUseResponse

IN_USE_RESPONSES: dict[ActionResourceKind, type[ResourceUsedByResponse]] = {
    ActionResourceKind.WEBHOOK: WebhookInUseResponse,
    ActionResourceKind.OPENBOWER_SIGNAL: OpenBowerSignalInUseResponse,
    ActionResourceKind.LLM_CONNECTION: LLMConnectionInUseResponse,
    ActionResourceKind.SLACK_CONNECTION: SlackConnectionInUseResponse,
}


def in_use_response(kind: ActionResourceKind, used: ResourceUsedByResponse, detail: str) -> ResourceUsedByResponse:
    """`kind`'s in-use refusal: `used` (who uses it) with `detail`, what to do first."""
    return IN_USE_RESPONSES[kind].model_validate({**used.model_dump(), "detail": detail})
