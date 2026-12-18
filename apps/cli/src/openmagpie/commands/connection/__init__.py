"""`magpie connection` command group: what an account keeps to work with
another service (an OpenBower server and API key).

`_apps` owns the typer app; importing `_crud` and `_check` registers their
verbs as a side effect. `connection_app` is what cli.py mounts.
"""

from . import _check, _crud  # noqa: F401  side-effect: register verbs
from ._apps import connection_app

__all__ = ["connection_app"]
