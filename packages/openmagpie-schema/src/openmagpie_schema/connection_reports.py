"""What a connection's service reported when last checked, as the server
keeps it on the connection (`reported`): what every kind's says
(`ConnectionReport`: whether it answered, and if not why) and, per kind,
what it lists (`LLMReport`: the models an LLM serves) or which of its
accounts it is (`SlackReport`: a Slack workspace). A kind keeps one when
its entry in `CONNECTION_KINDS` names its class (`report`).

Also the shape kept on a connection's row, so a field added here takes a
default (a row it can't read is read as not reported yet)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Self

from pydantic import AwareDatetime, BaseModel, Field

from .connection_checks import ConnectionCheckResponse

# The most model names an LLM's report keeps (its check's list).
LLM_REPORT_MODELS_MAX = 500


def llm_serves(models: Sequence[str], model: str) -> bool:
    """Whether `model` is one of `models`, an LLM's list; a name without a
    tag is its `:latest` (Ollama lists `llama3:latest` and runs `llama3` as it)."""
    return model in models or (":" not in model and f"{model}:latest" in models)


class ConnectionReport(BaseModel):
    """What a connection's service said, and when (`reported_at`, the one
    record of it): whether it answered (`available`, else why not in
    `unreachable_reason`, about the setting `unreachable_field`), and, when
    it answered, whether it refused the connection's settings (`problem`, a
    key it didn't take or a default model it doesn't serve, about the
    setting `field`). The two are kept apart, so a run that learns only
    whether it answers never loses what the check found. Checked again in
    the background once it's due."""

    available: bool
    unreachable_reason: str | None = None
    unreachable_field: str | None = None
    problem: str | None = None
    field: str | None = None
    reported_at: AwareDatetime

    def listed(self) -> list[str]:
        """What the service lists (an LLM's models); a kind that lists
        nothing lists none."""
        return []

    def service_id(self) -> str | None:
        """Which of the service's accounts its last check reached (a Slack
        workspace's id); None for a kind whose service has one."""
        return None

    def service_name(self) -> str | None:
        """What the service calls that account (a Slack workspace's name);
        None for a kind whose service has one."""
        return None

    @classmethod
    def of_check(
        cls, result: ConnectionCheckResponse, *, at: AwareDatetime, prior: ConnectionReport | None = None
    ) -> Self:
        """A check's answer as a report, over the one kept before it
        (`prior`, for what a check that didn't get that far can't say). A
        service that replied answered, so a refusal from it is a `problem`
        with its settings, not a reason it can't be reached."""
        answered = result.ok or result.answered
        refused = answered and not result.ok
        return cls(
            available=answered,
            unreachable_reason=None if answered else result.error,
            unreachable_field=None if answered else result.field,
            problem=result.error if refused else None,
            field=result.field if refused else None,
            reported_at=at,
        )

    def marked(self, *, available: bool, reason: str | None, field: str | None) -> Self:
        """What a run learned over this report: it answered, or couldn't be
        reached, why (`reason`) and about which setting (`field`). What its
        check found (what it lists, a problem and its setting, when) stays."""
        return self.model_copy(
            update={
                "available": available,
                "unreachable_reason": None if available else reason,
                "unreachable_field": None if available else field,
            }
        )


class LLMReport(ConnectionReport):
    """An LLM's report: plus the models it serves (`models`): a check's
    list, replaced by each check (empty when it couldn't list them), and
    kept as is by a run's mark, so one blip doesn't empty the list."""

    models: list[str] = Field(default_factory=list)

    def listed(self) -> list[str]:
        return self.models

    def says_serves(self, model: str) -> bool | None:
        """Whether it serves `model`, as its last check listed: None when
        that list can't say what it doesn't serve (it listed none, or as
        many as a report keeps, so it may be cut short) or for no model
        (`""`: the connection's default, which it serves)."""
        if not model or not self.models or len(self.models) >= LLM_REPORT_MODELS_MAX:
            return None
        return llm_serves(self.models, model)

    @classmethod
    def of_check(
        cls, result: ConnectionCheckResponse, *, at: AwareDatetime, prior: ConnectionReport | None = None
    ) -> Self:
        # The check already caps its list at LLM_REPORT_MODELS_MAX.
        return super().of_check(result, at=at).model_copy(update={"models": result.listed()})


class SlackReport(ConnectionReport):
    """A Slack connection's report: plus the workspace a check last
    reached (`workspace`, `workspace_id`), replaced by each check that
    reached one and kept by one that didn't (Slack down, a token it doesn't
    take), so a blip never loses which workspace the connection is. An edit
    refuses a token for another workspace than this one (`service_id`);
    with none, nothing."""

    # Stored under these names; read as any kind's through service_name() / service_id().
    workspace: str | None = None
    workspace_id: str | None = None

    def service_id(self) -> str | None:
        return self.workspace_id

    def service_name(self) -> str | None:
        return self.workspace

    @classmethod
    def of_check(
        cls, result: ConnectionCheckResponse, *, at: AwareDatetime, prior: ConnectionReport | None = None
    ) -> Self:
        report = super().of_check(result, at=at)
        if result.service_id() is None and isinstance(prior, SlackReport):
            return report.model_copy(update={"workspace": prior.workspace, "workspace_id": prior.workspace_id})
        return report.model_copy(update={"workspace": result.service_name(), "workspace_id": result.service_id()})
