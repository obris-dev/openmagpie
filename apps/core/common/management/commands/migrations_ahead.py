"""Whether the database has migrations this version doesn't: a dump from a
newer OpenMagpie, which this version can't run. magpie-admin's restore checks
a dump with it before swapping it in. Names them on stdout, one per line, and
exits CHECK_HOLDS_EXIT_CODE when there are any (the rule:
common.applied_migrations), 0 when there are none; a database with no migration history is an error
(it couldn't tell).
"""

import sys
from typing import Any

from django.core.management.base import CommandError

from common.applied_migrations import NoMigrationHistory, database_migrations_ahead
from common.commands import CHECK_HOLDS_EXIT_CODE, CheckCommand


class Command(CheckCommand):
    help = (
        f"Exit {CHECK_HOLDS_EXIT_CODE}, naming them, when the database has migrations past this version's "
        "(a newer version's dump)."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            ahead = database_migrations_ahead()
        except NoMigrationHistory as exc:
            raise CommandError(str(exc)) from exc
        if ahead:
            self.stdout.write("\n".join(ahead))
            sys.exit(CHECK_HOLDS_EXIT_CODE)
