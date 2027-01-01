"""`SlackCheckOperation(settings).run()`: check a Slack connection with
`auth.test` (who the bot token is, and the scopes it has), and say what
Slack answered under the setting it's about; the workspace's name and id
whenever `auth.test` reached it (a token short of a scope too), which the
connection service holds an edit to (`held_to_its_account`)."""

from __future__ import annotations

from integrations.checks import ConnectionCheckBase
from openmagpie_schema.connection_checks import SlackCheckResponse
from openmagpie_schema.slack import SlackSettings

from ..exceptions import SlackError
from ..services.client import SlackClient
from ..words import TOKEN, said, scopes_missing


class SlackCheckOperation(ConnectionCheckBase[SlackSettings]):
    SETTINGS = SlackSettings

    def _check(self) -> SlackCheckResponse:
        try:
            workspace = SlackClient(api_url=self.settings.api_url, bot_token=self.settings.bot_token).auth_test()
        except SlackError as exc:
            words, field, answered = said(exc, self.settings.api_url)
            return SlackCheckResponse(ok=False, answered=answered, error=words, field=field)
        # The workspace the token reached, said with a refusal too: it's how
        # the connection is told apart, and the one an edit is held to.
        reached = SlackCheckResponse(
            ok=True, answered=True, workspace=workspace.team or None, workspace_id=workspace.team_id or None
        )
        if workspace.missing_scopes:
            words = scopes_missing(workspace.missing_scopes)
            return reached.model_copy(update={"ok": False, "error": words, "field": TOKEN})
        return reached
