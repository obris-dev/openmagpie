"""Whether this server has any user yet. magpie-admin's import only moves a
checkout into a fresh install, and checks with it first.

Exits CHECK_HOLDS_EXIT_CODE when there's at least one user, 0 when there
are none.
"""

import sys
from typing import Any

from accounts.services import UserService
from common.commands import CHECK_HOLDS_EXIT_CODE, CheckCommand


class Command(CheckCommand):
    help = f"Exit {CHECK_HOLDS_EXIT_CODE} when this server has any user, 0 when it has none."

    def handle(self, *args: Any, **options: Any) -> None:
        if UserService.Global.any_exist():
            sys.exit(CHECK_HOLDS_EXIT_CODE)
