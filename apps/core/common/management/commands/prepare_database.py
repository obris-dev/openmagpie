"""Everything a database needs before core serves it, in one boot: the
migrations, the cache table core's health check uses, the CLI's sign-in
app, and the server's LLM settings handed to its accounts (once). A self-hosted install's `setup` service runs it on every start; each
step is idempotent, and a step that fails stops the rest.
"""

from typing import Any

from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Migrate, create the cache table, the CLI's OAuth app, and the accounts' first LLM connection (idempotent)."

    def handle(self, *args: Any, **options: Any) -> None:
        call_command("migrate", interactive=False, stdout=self.stdout, stderr=self.stderr)
        call_command("createcachetable", stdout=self.stdout, stderr=self.stderr)
        call_command("bootstrap_oauth_app", stdout=self.stdout, stderr=self.stderr)
        call_command("seed_llm_connections", stdout=self.stdout, stderr=self.stderr)
