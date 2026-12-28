"""`LLMConnectionSeed`: the server's own LLM settings (`ENGINE_BASE_URL`,
`ENGINE_API_KEY`, `ENGINE_MODEL`, `ENGINE_REASONING_EFFORT`, set at install)
handed once to the accounts there as each one's default LLM connection.

A server upgraded onto LLM connections hands them to every account it has
as it starts (`seed_existing`, from `prepare_database`); a new install has
none then, and hands them to its first account as it's created
(`seed_new_account`, from signup and the quickstart). Either way it's spent
after (a `ConnectionSeed` row, its claim): accounts created later start
with no connection and add their own. Settings with no address or no model
hand nothing off, and leave it unspent."""

from __future__ import annotations

import logging
from urllib.parse import urlsplit

from django.conf import settings
from django.db import IntegrityError, transaction
from pydantic import ValidationError

from accounts.services.profiles import UserProfileGlobal
from openmagpie_schema.connections import OpenAICompatSettings

from ..models import ConnectionSeed
from ..services import ConnectionService

logger = logging.getLogger("integrations")

SEED_KEY = "llm"


class LLMConnectionSeed:
    """Hand the server's LLM settings off, once."""

    def seed_existing(self) -> int:
        """Give every account there now (not a service account, with an
        owner) a default connection from the settings; how many got one.
        None when it's spent, there are no settings, or no accounts yet."""
        llm = self._settings()
        if llm is None or self._spent():
            return 0
        owners = UserProfileGlobal.first_owner_by_account()
        if not owners:
            return 0
        return self._hand_off(llm, owners)

    def seed_new_account(self, *, account_id: str, user_id: str) -> bool:
        """Give a new account a default connection from the settings, unless
        it's spent; whether it got one."""
        llm = self._settings()
        if llm is None or self._spent():
            return False
        return self._hand_off(llm, {account_id: user_id}) > 0

    @staticmethod
    def _spent() -> bool:
        return ConnectionSeed.objects.filter(key=SEED_KEY).exists()

    @staticmethod
    def _hand_off(llm: OpenAICompatSettings, owners: dict[str, str]) -> int:
        """The claim, then a connection for each account, in one transaction:
        another start or signup that claims first leaves this one nothing."""
        name = urlsplit(llm.base_url).hostname or llm.base_url
        try:
            with transaction.atomic():
                ConnectionSeed.objects.create(key=SEED_KEY)
                for account_id, user_id in owners.items():
                    svc = ConnectionService(account_id=account_id)
                    if svc.default_llm() is None:
                        svc.seed(user_id=user_id, name=name, settings=llm)
        except IntegrityError:
            return 0  # claimed meanwhile
        logger.info("llm seed: handed the server's LLM settings to %d account(s)", len(owners))
        return len(owners)

    @staticmethod
    def _settings() -> OpenAICompatSettings | None:
        """The server's LLM settings as a connection's, or None when there's
        no address or model to hand off (or they don't pass a connection's
        checks, said in the log)."""
        if not settings.ENGINE_BASE_URL or not settings.ENGINE_MODEL:
            return None
        try:
            return OpenAICompatSettings(
                base_url=settings.ENGINE_BASE_URL,
                api_key=settings.ENGINE_API_KEY,
                default_model=settings.ENGINE_MODEL,
                reasoning_effort=settings.ENGINE_REASONING_EFFORT or None,
            )
        except ValidationError as exc:
            logger.warning("llm seed: the ENGINE_* settings aren't a valid LLM connection, not handed off: %s", exc)
            return None
