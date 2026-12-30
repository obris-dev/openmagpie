"""`magpie connection` command group: what an account keeps to work with
another service (its OpenBower server, its LLMs, its Slack workspaces), each
with its address and its secret (an API key, a bot token).

`_apps` owns the typer app; importing `_crud`, `_check` and `_delete`
registers their verbs as a side effect. `connection_app` is what cli.py mounts.
"""

from . import _check, _crud, _delete  # noqa: F401  side-effect: register verbs
from ._apps import connection_app

__all__ = ["connection_app"]
