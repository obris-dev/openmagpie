"""`manage.py engine_status` - report the LLM reachability + available models
of each account's LLM connection, using the REAL engine (the OpenAI
client, from inside the container so it hits the LLM by the same network path
a judge will). The single in-container reachability check: the quickstart's
tick step gates on the exit code (0 = every one reachable, 1 = one isn't, or
there's none), and an operator can run it to debug a connection. Read-only;
never mutates anything."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from engine import registry as engine_registry
from integrations.services import ConnectionNeeded, ConnectionService
from openmagpie_schema.connections import ConnectionKind

# The most accounts' connections one run reports.
MAX_ACCOUNTS = 20


class Command(BaseCommand):
    help = "Report each account's LLM connection's reachability + models; exit 1 if one is unreachable."

    def handle(self, *args: Any, **options: Any) -> None:
        account_ids = ConnectionService.Global.llm_accounts(MAX_ACCOUNTS)
        if not account_ids:
            raise CommandError("No account has an LLM connection yet.")
        failed: list[str] = []
        for account_id in account_ids:
            svc = ConnectionService(account_id=account_id)
            connection = svc.find_by_kind(ConnectionKind.OPENAI_COMPAT)
            if connection is None:
                continue  # deleted since the ids were read
            label = f"account {account_id}"
            try:
                usable = svc.usable_of(connection)
            except ConnectionNeeded as exc:
                failed.append(f"{label}: {exc}")
                continue
            # status() never raises: it maps unreachable / auth / shape-drift
            # into an EngineStatus with a reason instead.
            status = engine_registry.engine_of(usable.settings).status()
            if not status.available:
                fix = f" {status.how_to_fix}" if status.how_to_fix else ""
                failed.append(f"{label}: {status.unreachable_reason or 'the LLM is unreachable'}{fix}")
                continue
            models = ", ".join(status.available_models) or "(none reported)"
            # The reasoning effort rides with the default model's requests, so a
            # run refused over it can be traced from here.
            effort = getattr(usable.settings, "reasoning_effort", None)
            sent = f"; reasoning effort {effort.value!r}" if effort else ""
            self.stdout.write(
                f"{label}: LLM reachable; default model {status.default_model!r}{sent}; available: {models}"
            )
        if failed:
            # CommandError (not SystemExit): still exits 1 for tick.sh's gate,
            # but is catchable under call_command instead of tearing down a runner.
            raise CommandError("\n".join(failed))
