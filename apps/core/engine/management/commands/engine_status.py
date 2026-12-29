"""`manage.py engine_status` - one account's default LLM connection: whether it
answers and the models it serves, asked now by its check (from inside the
container, so it reaches the LLM by the same network path a judgment does)
and kept as its report, as Check now does.
The account is `--account` or `--email`'s, or the only one with an LLM
connection. While another check of it runs, it waits for that one to end,
then checks. Exit 0 when it answers and accepts the connection's settings;
1 when it doesn't answer, refuses them (a key it doesn't take, no API at the
address, a default model it doesn't serve), there's none, or no check
finished: the quickstart's tick gates on it, and an operator can run it to
see why an account's runs can't use its LLM."""

import time
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from accounts.services import AccountService, UserService
from engine.operations.engine_list import EngineListOperation, engine_status_of
from integrations.services import ConnectionService, ReportRead

# The connection's reasoning setting (`OpenAICompatSettings.reasoning_effort`), stored in the clear.
REASONING_FIELD = "reasoning_effort"

# How long it waits between asks while another check of the connection runs.
_WAIT_SECONDS = 1


class Command(BaseCommand):
    help = "Report one account's default LLM connection's reachability + models; exit 1 if it can't be used."

    def add_arguments(self, parser: CommandParser) -> None:
        who = parser.add_mutually_exclusive_group()
        who.add_argument("--account", help="The account's id.")
        who.add_argument("--email", help="An owner's email: their account.")

    def handle(self, *args: Any, **options: Any) -> None:
        account_id = _account_id(account=options.get("account"), email=options.get("email"))
        read = _checked(EngineListOperation(account_id=account_id))
        if read is None:
            raise CommandError(f"Account {account_id} has no LLM connection.")
        default, status = read.connection, engine_status_of(read)
        if not status.available:
            # CommandError (not SystemExit): still exits 1 for tick.sh's gate,
            # but is catchable under call_command instead of tearing down a runner.
            raise CommandError(status.unreachable_reason or "The LLM is unreachable.")
        if status.problem:
            # It answered but refused the settings: every run on it is refused too.
            raise CommandError(status.problem)
        models = ", ".join(status.available_models) or "(none reported)"
        # The reasoning effort rides with the default model's requests, so a
        # run refused over it can be traced from here.
        effort = default.settings.get(REASONING_FIELD)
        sent = f"; reasoning effort {effort!r}" if effort else ""
        self.stdout.write(
            f"{default.name}: LLM reachable; default model {status.default_model!r}{sent}; available: {models}."
        )


def _checked(engines: EngineListOperation) -> ReportRead | None:
    """The default asked now; while another check of it runs (its lock
    held), asked again once that one ends, up to the lock's lifetime."""
    deadline = time.monotonic() + settings.CONNECTION_CHECK_LOCK_TIMEOUT_SECONDS
    read = engines.check_default()
    while read is not None and read.checking and time.monotonic() < deadline:
        time.sleep(_WAIT_SECONDS)
        read = engines.check_default()
    if read is not None and read.checking:
        raise CommandError("A check of this LLM connection didn't finish. Run this again in a moment.")
    return read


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
