"""`LLMConnectionSeedOperation`: a fresh install's first account gets the server's
LLM settings (`ENGINE_BASE_URL`, `ENGINE_API_KEY`, `ENGINE_MODEL`,
`ENGINE_REASONING_EFFORT`, set at install) as its LLM connection, as it's
created (from signup and the quickstart). Accounts created after it start
with no connection and add their own. The accounts a server had when it
moved onto LLM connections got theirs from migration 0003. Settings with no
address or no model hand nothing off."""

from __future__ import annotations

import logging

from django.conf import settings
from django.db import connection, transaction
from pydantic import ValidationError

from accounts.services import AccountService
from openmagpie_schema.connections import ConnectionKind, LLMApi, OpenAICompatSettings, ReasoningEffort

from ..services import ConnectionService

logger = logging.getLogger("integrations")


# The lock first signups take in turn (`pg_advisory_xact_lock`): two at
# once can't both be the server's only account.
_FIRST_ACCOUNT_LOCK = 0x4C4C4D5345454400


class LLMConnectionSeedOperation:
    """Hand the server's LLM settings to a new account when it's the
    server's only one. Runs in the caller's transaction (signup's) when there
    is one: a second signup at the same moment waits for it to commit, then
    sees this account and gets nothing."""

    def __init__(self, *, account_id: str, user_id: str) -> None:
        self.account_id = account_id
        self.user_id = user_id

    def run(self) -> bool:
        """Whether the account got a connection."""
        llm = self.handed_off_settings()
        if llm is None:
            return False
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_FIRST_ACCOUNT_LOCK])
            if AccountService.Global.others_exist(self.account_id):
                return False
            svc = ConnectionService(account_id=self.account_id)
            if svc.find_by_kind(ConnectionKind.LLM) is not None:
                return False
            svc.seed(user_id=self.user_id, settings=llm)
        logger.info("llm seed: handed the server's LLM settings to the first account")
        return True

    @staticmethod
    def handed_off_settings() -> OpenAICompatSettings | None:
        """The server's LLM settings as a connection's, or None when there's
        no address or model to hand off (or they don't pass a connection's
        checks, said in the log)."""
        if not settings.ENGINE_BASE_URL or not settings.ENGINE_MODEL:
            return None
        effort = settings.ENGINE_REASONING_EFFORT.strip() or None
        if effort is not None and effort not in set(ReasoningEffort):
            logger.warning("llm seed: ENGINE_REASONING_EFFORT isn't one a connection takes; handed off without it")
            effort = None
        try:
            return OpenAICompatSettings(
                api=LLMApi.OPENAI_COMPAT,
                base_url=settings.ENGINE_BASE_URL,
                api_key=settings.ENGINE_API_KEY,
                default_model=settings.ENGINE_MODEL,
                reasoning_effort=effort,
            )
        except ValidationError as exc:
            logger.warning("llm seed: the ENGINE_* settings aren't a valid LLM connection, not handed off: %s", exc)
            return None
