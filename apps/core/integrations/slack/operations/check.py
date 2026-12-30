"""`SlackCheckOperation(settings).run()`: check a Slack connection with
`auth.test` (who the bot token is, and the scopes it has), and say what
Slack answered under the setting it's about; the workspace's name and id
whenever `auth.test` reached it (a token short of a scope, or for another
workspace, too). Given the workspace a saved connection is (`workspace_id`),
a token for another one is refused."""

from __future__ import annotations

import time

from openmagpie_schema.connections import ConnectionCheckResponse
from openmagpie_schema.slack import SlackSettings

from ..exceptions import SlackError
from ..services.client import SlackClient
from ..words import ANOTHER_WORKSPACE, TOKEN, said, scopes_missing


class SlackCheckOperation:
    def __init__(self, slack: SlackSettings, *, workspace_id: str | None = None) -> None:
        self.slack = slack
        self.workspace_id = workspace_id

    def run(self) -> ConnectionCheckResponse:
        started = time.monotonic()
        result = self._check()
        return result.model_copy(update={"duration_ms": int((time.monotonic() - started) * 1000)})

    def _check(self) -> ConnectionCheckResponse:
        try:
            workspace = SlackClient(api_url=self.slack.api_url, bot_token=self.slack.bot_token).auth_test()
        except SlackError as exc:
            words, field, answered = said(exc, self.slack.api_url)
            return ConnectionCheckResponse(ok=False, answered=answered, error=words, field=field)
        # The workspace the token reached, said with a refusal too: it's how
        # the connection is told apart, and the one an edit is held to.
        reached = ConnectionCheckResponse(
            ok=True, answered=True, workspace=workspace.team or None, workspace_id=workspace.team_id or None
        )
        if workspace.missing_scopes:
            words = scopes_missing(workspace.missing_scopes)
            return reached.model_copy(update={"ok": False, "error": words, "field": TOKEN})
        if self.workspace_id and workspace.team_id and workspace.team_id != self.workspace_id:
            words = ANOTHER_WORKSPACE.format(workspace=workspace.team or workspace.team_id)
            return reached.model_copy(update={"ok": False, "error": words, "field": TOKEN})
        return reached
