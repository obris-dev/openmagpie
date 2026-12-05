"""Delete dead OAuth tokens so the token tables stop growing.

Every browser refresh and CLI refresh mints a new access + refresh pair and
revokes the old one, so without a sweep the rows pile up forever. This runs
django-oauth-toolkit's own `clear_expired`, which deletes:

- refresh tokens revoked more than `REFRESH_TOKEN_EXPIRE_SECONDS` ago,
- refresh tokens whose access token expired more than that long ago,
- expired access tokens with no refresh token attached (and their id tokens
  and grants).

Reuse detection doesn't lose anything: a refresh token is revoked after it was
created, so once it has been revoked for the full refresh lifetime it would be
refused as expired anyway. Personal access tokens (`CliToken`) are a separate
table and are not touched.

Scheduled (daily up-jobs ticker / cron). SingleFlightCommand so a slow sweep
is never doubled up.
"""

import logging
from typing import Any

from oauth2_provider.models import clear_expired

from common.commands import SingleFlightCommand

logger = logging.getLogger("auth_api")


class Command(SingleFlightCommand):
    help = "Delete expired and long-revoked OAuth tokens."

    def handle(self, *args: Any, **options: Any) -> None:
        clear_expired()
        logger.info("expired OAuth tokens cleared")
