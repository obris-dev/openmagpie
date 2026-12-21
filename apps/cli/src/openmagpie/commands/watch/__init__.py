"""`magpie watch` command group.

`_apps` owns the typer apps; importing `_actions`, `_action_fields`, `_action_config`, `_action_auth`, `_action_move`, `_action_test`, `_bower`, `_crud`, `_lifecycle`, `_list` registers
their verbs onto those apps as a side effect. `watch_app` is what cli.py mounts.
(Backfill is NOT here: it's a flat top-level noun, `magpie backfill`, in
`commands/backfill.py`, like `activity` / `delivery`.)
"""

from . import (  # noqa: F401  side-effect: register verbs
    _action_auth,
    _action_config,
    _action_fields,
    _action_move,
    _action_test,
    _actions,
    _bower,
    _crud,
    _lifecycle,
    _list,
)
from ._apps import watch_app

__all__ = ["watch_app"]
