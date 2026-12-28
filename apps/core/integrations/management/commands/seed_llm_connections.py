"""`manage.py seed_llm_connections`: hand the server's LLM settings
(`ENGINE_*`) to the accounts there, once (`LLMConnectionSeed.seed_existing`).
Run on every start by `prepare_database`; a no-op once spent, or before
there's an account (the first one gets them as it's created)."""

from typing import Any

from django.core.management.base import BaseCommand

from integrations.operations.seed import LLMConnectionSeed


class Command(BaseCommand):
    help = "Give each account the server's LLM settings as its default LLM connection, once (idempotent)."

    def handle(self, *args: Any, **options: Any) -> None:
        if seeded := LLMConnectionSeed().seed_existing():
            self.stdout.write(f"Gave {seeded} account(s) an LLM connection from the server's settings.")
