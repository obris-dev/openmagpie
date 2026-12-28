"""`manage.py engine_status` - one account's default LLM connection: whether it
answers and the models it serves, using the REAL engine (from inside the
container, so it reaches the LLM by the same network path a judgment does).
The account is `--account` or `--email`'s, or the only one with an LLM
connection. Exit 0 when it answers, 1 when it doesn't or there's none: the
quickstart's tick gates on it, and an operator can run it to see why an
account's runs can't reach its LLM. Read-only."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from accounts.services import AccountService, UserService
from engine.operations.probe import LLMProbeOperation
from integrations.services import ConnectionService

# The connection's reasoning setting (`OpenAICompatSettings.reasoning_effort`), stored in the clear.
REASONING_FIELD = "reasoning_effort"


class Command(BaseCommand):
    help = "Report one account's default LLM connection's reachability + models; exit 1 if it doesn't answer."

    def add_arguments(self, parser: CommandParser) -> None:
        who = parser.add_mutually_exclusive_group()
        who.add_argument("--account", help="The account's id.")
        who.add_argument("--email", help="An owner's email: their account.")

    def handle(self, *args: Any, **options: Any) -> None:
        account_id = _account_id(account=options.get("account"), email=options.get("email"))
        probe = LLMProbeOperation(account_id=account_id)
        default = probe.default
        status = probe.default_status()
        if status is None or default is None:
            raise CommandError(f"Account {account_id} has no LLM connection.")
        if not status.available:
            fix = f" {status.how_to_fix}" if status.how_to_fix else ""
            # CommandError (not SystemExit): still exits 1 for tick.sh's gate,
            # but is catchable under call_command instead of tearing down a runner.
            raise CommandError(f"{status.unreachable_reason or 'The LLM is unreachable.'}{fix}")
        models = ", ".join(status.available_models) or "(none reported)"
        # The reasoning effort rides with the default model's requests, so a
        # run refused over it can be traced from here.
        effort = default.settings.get(REASONING_FIELD)
        sent = f"; reasoning effort {effort!r}" if effort else ""
        self.stdout.write(
            f"{default.name}: LLM reachable; default model {status.default_model!r}{sent}; available: {models}"
        )


def _account_id(*, account: str | None, email: str | None) -> str:
    """The account asked about: the one named, an owner's, or the only one
    with an LLM connection."""
    if account:
        return account
    if email:
        user = UserService.Global.find_by_email(email.strip().lower())
        account_id = AccountService.Global.primary_account_id_for(user_id=str(user.id)) if user else None
        if account_id is None:
            raise CommandError(f"No account has an owner with the email {email}.")
        return account_id
    account_ids = ConnectionService.Global.llm_accounts(2)
    if not account_ids:
        raise CommandError("No account has an LLM connection yet.")
    if len(account_ids) > 1:
        raise CommandError("Several accounts have an LLM connection: pass --account or --email.")
    return account_ids[0]
