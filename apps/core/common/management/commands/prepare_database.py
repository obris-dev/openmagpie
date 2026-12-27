"""Everything a database needs before core serves it, in one boot: the
migrations, the cache table core's health check uses, and the CLI's sign-in
app. A self-hosted install's `setup` service runs it on every start; each
step is idempotent, and a step that fails stops the rest.
"""

from typing import Any

from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Migrate, create the cache table, and create the CLI's OAuth app (idempotent)."

    def handle(self, *args: Any, **options: Any) -> None:
        call_command("migrate", interactive=False, stdout=self.stdout, stderr=self.stderr)
        call_command("createcachetable", stdout=self.stdout, stderr=self.stderr)
        call_command("bootstrap_oauth_app", stdout=self.stdout, stderr=self.stderr)
