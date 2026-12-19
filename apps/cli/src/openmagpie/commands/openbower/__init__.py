"""`magpie openbower` command group: what the account keeps for OpenBower
beyond its connection (`magpie connection`). `signal`: its saved signals.

`_apps` owns the typer apps; importing `_signal` registers its verbs as a
side effect. `openbower_app` is what cli.py mounts."""

from . import _signal  # noqa: F401  side-effect: register verbs
from ._apps import openbower_app

__all__ = ["openbower_app"]
