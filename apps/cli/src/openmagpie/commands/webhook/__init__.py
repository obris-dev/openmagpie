"""`magpie webhook` command group: an account's saved webhooks.

`_apps` owns the typer app; importing `_crud`, `_auth` and `_send_test` registers
their verbs as a side effect. `webhook_app` is what cli.py mounts.
"""

from . import _auth, _crud, _send_test  # noqa: F401  side-effect: register verbs
from ._apps import webhook_app

__all__ = ["webhook_app"]
