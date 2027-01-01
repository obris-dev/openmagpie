"""What a connection's check says: what every kind's does
(`ConnectionCheckResponse`: whether its settings work, else what's wrong
under which setting) and, per kind, what else it learned
(`LLMCheckResponse`: the models an LLM serves, and where a nearby address
answers; `SlackCheckResponse`: the workspace a token is for). A kind's check answers the class its entry
in `CONNECTION_KINDS` names (`check_result`), as its report is the class
named there (`report`)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ConnectionCheckResponse(BaseModel):
    """What the service said: `ok`, else `error` (about `field`), and how
    long; `answered`: it replied, ok or not, vs never reached."""

    ok: bool
    answered: bool = False
    error: str | None = None
    field: str | None = None
    duration_ms: int = 0

    def listed(self) -> list[str]:
        """What the service lists (an LLM's models); a kind that lists
        nothing lists none."""
        return []

    def service_id(self) -> str | None:
        """Which of the service's accounts the check reached (a Slack
        workspace's id); None for a kind whose service has one."""
        return None

    def service_name(self) -> str | None:
        """What the service calls that account (a Slack workspace's name);
        None for a kind whose service has one."""
        return None


class LLMCheckResponse(ConnectionCheckResponse):
    """An LLM's check: also the models it serves (`models`, empty when it
    answered without a list) and, when a check of unsaved settings couldn't
    reach the address or found no API there, a nearby address that answers
    as one (`answers_at`, else None)."""

    models: list[str] = Field(default_factory=list)
    answers_at: str | None = None

    def listed(self) -> list[str]:
        return self.models


class SlackCheckResponse(ConnectionCheckResponse):
    """A Slack connection's check: also the workspace `auth.test` said the
    token is for (`workspace`, `workspace_id`), whenever it reached Slack,
    a token short of a scope too."""

    workspace: str | None = None
    workspace_id: str | None = None

    def service_id(self) -> str | None:
        return self.workspace_id

    def service_name(self) -> str | None:
        return self.workspace
