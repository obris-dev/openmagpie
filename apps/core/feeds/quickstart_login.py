"""The quickstart's login as seed_quickstart makes it: its email (SEED_EMAIL,
else QUICKSTART_EMAIL). quickstart_password checks the same login."""

import os

from feeds.constants import QUICKSTART_EMAIL


def quickstart_email() -> str:
    return os.environ.get("SEED_EMAIL", QUICKSTART_EMAIL).strip().lower()
