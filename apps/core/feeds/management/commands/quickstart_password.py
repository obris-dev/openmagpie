"""Whether the quickstart's login still has its example password, which is
public. A self-hosted install that took in a quickstart's database (an
import or a restore) checks with it before the web app is on the network.

Exits CHECK_HOLDS_EXIT_CODE and prints the login's email when the password
is still the example one, 0 when there's no such login or its password was
changed. The login is seed_quickstart's (SEED_EMAIL, else the default).
Unlike seed_quickstart, it runs anywhere: it only reads.
"""

import sys
from typing import Any

from accounts.services import UserService
from common.commands import CHECK_HOLDS_EXIT_CODE, CheckCommand
from feeds.constants import QUICKSTART_PASSWORD
from feeds.quickstart_login import quickstart_email


class Command(CheckCommand):
    help = (
        f"Exit {CHECK_HOLDS_EXIT_CODE}, printing its email, when the quickstart's login still has its example password."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        user = UserService.Global.find_by_email(quickstart_email())
        if user is not None and UserService.Global.password_matches(user, QUICKSTART_PASSWORD):
            self.stdout.write(user.email)
            sys.exit(CHECK_HOLDS_EXIT_CODE)
