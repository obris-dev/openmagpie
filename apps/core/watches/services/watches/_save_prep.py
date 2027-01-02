"""`SavePrepMixin.prepared(actions)` on `WatchActionService`: a save's
steps as each kind readies them before they're saved, through its action's
optional `prepare_for_save(account_id, steps)` (a Slack step names its
recipient). Every step write calls it itself, first thing (`add`,
`set_config`, `WatchService.create` and `update`, and the whole-watch dry
run's `preview_chain`), so no caller has to. A kind's hook may call out to
its service, so it runs before the write takes any lock or opens a
transaction, and those writes are never called inside an outer one (the
chain lock's rule too). Each step goes in with the config it has saved
(matched by its `id`, None for a new one), read in one query, and only when
a kind in the save has a hook."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import TYPE_CHECKING

from openmagpie_schema.watch import WatchActionInput
from openmagpie_schema.watch_actions import WatchActionConfigBase
from watches.actions import registry as actions_registry
from watches.models import WatchAction
from watches.registry import load_config

# The hook a kind's action may have, and its call: the account, and each of
# the kind's steps with its saved config; the steps back, in order.
SAVE_HOOK = "prepare_for_save"
SaveHook = Callable[[str, list[tuple[WatchActionInput, WatchActionConfigBase | None]]], list[WatchActionInput]]


class SavePrepMixin:
    account_id: str

    if TYPE_CHECKING:  # the chain service's own (StepLookupMixin), which it brings

        def get_many(self, ids: Iterable[str], /) -> dict[str, WatchAction]: ...

    def prepared(self, actions: Sequence[WatchActionInput]) -> list[WatchActionInput]:
        steps = list(actions)
        hooks = {kind: hook for kind in dict.fromkeys(str(step.kind) for step in steps) if (hook := _hook(kind))}
        if not hooks:
            return steps
        saved = self.get_many([step.id for step in steps if str(step.kind) in hooks and step.id])
        for kind, hook in hooks.items():
            places = [at for at, step in enumerate(steps) if str(step.kind) == kind]
            given = [(steps[at], _saved_config(saved.get(steps[at].id or ""), kind)) for at in places]
            readied = hook(self.account_id, given)
            if len(readied) != len(places):
                raise ValueError(f"{kind}'s {SAVE_HOOK} gave {len(readied)} steps for {len(places)}")
            for at, step in zip(places, readied, strict=True):
                steps[at] = step
        return steps


def _hook(kind: str) -> SaveHook | None:
    """A kind's save hook, None when it has none. A kind with no executor
    has none: its save is refused as it validates, not here."""
    try:
        action = actions_registry.get(kind)
    except KeyError:
        return None
    return getattr(action, SAVE_HOOK, None)


def _saved_config(row: WatchAction | None, kind: str) -> WatchActionConfigBase | None:
    """The saved step's config when it's the same kind, readable; else None."""
    if row is None or str(row.kind) != kind:
        return None
    try:
        return load_config(row)
    except ValueError:  # a config this server can't read: nothing to keep from it
        return None
