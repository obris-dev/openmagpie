"""Display helpers for `magpie watch`: the `list` columns + the detail field-table.

Split from `_crud` so the command module stays focused on the verbs (mirrors
`feed/_render`). The config/error normalizers that once lived here (shared by the read
AND write paths) now live in `_config` under a truer name; this module is display-only
(the `_print_*` helpers render to the console)."""

from __future__ import annotations

from typing import NamedTuple

from openmagpie_schema.watch_actions import ActionResource, EngineActionConfigBase, WatchActionConfigBase
from openmagpie_schema.watch_enums import ActionResourceKind

from ... import console
from ...api.watch import WatchActionWire, WatchMutationResponse, WatchView
from .._shared import col
from ._newer_steps import say_newer_steps

# Default `watch list` columns, as dot-paths into a watch record. ACTIVE maps the
# bool to the same active/paused label `watch get` shows; FEEDS is a list of feed
# ids the renderer joins with `, ` (scalars), not a JSON array. Empty cells render
# `-` on both surfaces (the uniform table convention; `get` aligns to it too).
_WATCH_COLUMNS = [
    col("ID:id"),
    col("NAME:name"),
    col("ACTIVE:is_active", fmt=console.active_or_paused),
    col("FEEDS:feed_ids"),
]


class _ResourceWords(NamedTuple):
    """How a step's resource of one kind is said: its noun when it's gone,
    and what it is to the step on a detail line."""

    noun: str
    role: str


# Every resource kind's words (held to `ActionResourceKind` by a test).
RESOURCE_WORDS: dict[ActionResourceKind, _ResourceWords] = {
    ActionResourceKind.WEBHOOK: _ResourceWords("a saved webhook", "sends to"),
    ActionResourceKind.OPENBOWER_SIGNAL: _ResourceWords("a saved OpenBower signal", "sends to"),
    ActionResourceKind.LLM_CONNECTION: _ResourceWords("an LLM connection", "runs on"),
    ActionResourceKind.SLACK_CONNECTION: _ResourceWords("a Slack connection", "posts through"),
}


def resource_label(action: WatchActionWire) -> str | None:
    """The resource a step points at (a saved webhook or a saved OpenBower
    signal it sends to, the LLM connection it runs on, the Slack connection
    it posts through), as a line names it:
    "Hiring alerts (wh1)", or, when the server names none (it's been
    deleted), "a saved webhook that's gone (wh1)". Its own config holds only
    the id. None when it points at none (sends to its own URL, runs on the
    default LLM, a kind that never does) or its config can't be read (a
    plugin kind's dict, or a newer server's shape)."""
    resource = _resource(action)
    return None if resource is None else _label(action, resource)


def _label(action: WatchActionWire, resource: ActionResource) -> str:
    return named_resource(action.resource_name, resource.id, RESOURCE_WORDS[resource.kind].noun)


def resource_field(action: WatchActionWire) -> tuple[str, str] | None:
    """A step's resource as a detail line: what it is to the step ("sends
    to", "runs on") and `resource_label`, or "runs on" the default LLM for
    an LLM step that names none; None when it points at none."""
    config = action.config
    if (resource := _resource(action)) is not None:
        return RESOURCE_WORDS[resource.kind].role, _label(action, resource)
    if isinstance(config, EngineActionConfigBase):
        return RESOURCE_WORDS[ActionResourceKind.LLM_CONNECTION].role, "the default LLM"
    return None


def _resource(action: WatchActionWire) -> ActionResource | None:
    """What a step's typed config points at, or None (it points at none, or
    its config isn't typed: a plugin kind's dict, or a newer server's)."""
    config = action.config
    if not isinstance(config, WatchActionConfigBase):
        return None  # a plugin kind's dict, or a config this version can't read: nothing typed to name
    return config.resource()


def named_resource(name: str | None, resource_id: str, noun: str) -> str:
    """A resource by name and id, or, with no name, `noun` said gone."""
    return f"{name} ({resource_id})" if name else f"{noun} that's gone ({resource_id})"


def _print_watch(obj: WatchMutationResponse | WatchView, title: str) -> None:
    """Render a watch's config as a pivoted FIELD | VALUE table (the shared
    list renderer, matching feed get), then the action chain as its own
    table. is_active rides in the title, so it's not repeated as a row."""
    console.header(title)
    config_rows: list[tuple[str, str]] = [
        ("name", obj.name),
        ("feeds", ", ".join(obj.feed_ids) or console.EMPTY),
        ("chain", f"{len(obj.actions)} action(s)"),
    ]
    config_columns: list[console.Column[tuple[str, str]]] = [
        console.Column("FIELD", lambda kv: kv[0], width=16),
        # Uncapped: `feeds` is comma-joined feed ids, and there is no other
        # command that lists a watch's feed ids in full, so hiding them behind
        # an ellipsis strands the user. (Unlike feed get's `sources`, which is
        # a deliberate summary backed by `feed source list`.)
        console.Column("VALUE", lambda kv: kv[1], width=0),
    ]
    console.table(config_rows, config_columns)
    if not obj.actions:
        return
    console.log("")  # blank line between the config + chain tables
    chain_columns: list[console.Column[WatchActionWire]] = [
        console.Column("RANK", lambda a: str(a.rank)),
        console.Column("KIND", lambda a: a.kind),
        console.Column("SUMMARY", lambda a: a.summary.detail or console.EMPTY),
    ]
    console.table(obj.actions, chain_columns)
    say_newer_steps(obj.actions)
