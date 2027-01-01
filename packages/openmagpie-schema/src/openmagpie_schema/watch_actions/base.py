"""Shared base for every per-kind WatchAction config + the CLI summary.

Each concrete kind (semantic_filter, extract, webhook, bower, slack, log) lives in its own
sibling module and subclasses `WatchActionConfigBase`. The base declares
the read-path contract every kind MUST implement so a new kind can't ship
a silent hole (a blank preview, a secret-leaking dump).
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from typing import Any, ClassVar, NamedTuple

from pydantic import BaseModel

from openmagpie_schema.text import ID_MAX
from openmagpie_schema.urls import destination_urls
from openmagpie_schema.watch_enums import ActionResourceKind

from ._inputs import InputRef

# A resource's id, whatever its kind (the `WatchAction.resource_id` column's length).
RESOURCE_ID_MAX = ID_MAX


class ActionResource(NamedTuple):
    """What a step points at that's saved apart from it (`ActionResourceKind`:
    a saved webhook, a saved OpenBower signal, an LLM or a Slack connection),
    as the step points at it: its kind and id."""

    kind: ActionResourceKind
    id: str


class WatchActionConfigSummary(BaseModel):
    """Display-only projection of an action config for the CLI preview.

    Built server-side from the typed config (the only place that knows
    the schema), so the CLI prints it without parsing the `config` blob ;
    no shadow schema on the client. `detail` is presentation, not a
    contract ; the action's `kind` is carried separately (the column /
    wire), so it isn't repeated here."""

    detail: str = ""


class WatchActionConfigBase(BaseModel):
    """Base for every action-kind config.

    Declares the read-path contract every kind MUST implement. No working
    defaults: a silent `summary()` shows a blank preview and a default
    `redacted_dump()` would leak a future kind's secrets. Fail loudly
    here, don't ship a silent hole. Mirrors `FeedConfig`.

    No `kind` field: the discriminator lives on the WatchAction row /
    write envelope, and the registry maps it to the right subclass. The
    concrete config is the pure kind-specific shape."""

    # A refusal never carries what was sent (`hide_input_in_errors`, merged
    # into every kind's own config): a step's config can hold secrets (a
    # webhook's URL, headers and sign-in), and an error's text can reach a log.
    model_config = {"hide_input_in_errors": True}

    # The action-kind string this config registers under (used by
    # watches.registry.register). A ClassVar constant, NOT a model field; every
    # concrete kind overrides it. Empty on the base so a subclass that forgets
    # it fails loudly at register() rather than registering under "".
    CONFIG_KIND: ClassVar[str] = ""
    # The config key a kind's input map is under (`input_map`), where a
    # refusal of one of its inputs points (`fields.<key>`); "" for none.
    INPUT_MAP_FIELD: ClassVar[str] = ""
    # Settings a client older than them would leave out of an edit (its model
    # ignores unknown keys), dropping a saved value it never saw: an edit
    # without one the step has saved is refused (`client_outdated`). Each key
    # with what a current client sends to clear it (or to do without it),
    # said in the refusal; every key must be one of the model's fields (the
    # core's registry checks it as a kind registers).
    KEPT_WHEN_SAVED: ClassVar[Mapping[str, str]] = {}
    # A kind that sends to a saved resource or to a target of its own (one
    # or the other): the config key holding the resource's id, and its own
    # target's keys. A client moving a step between the two clears the other
    # side with them. Empty for a kind with no own target (an LLM step's
    # connection is its resource, with nothing to clear); each must be one of
    # the model's fields (the core's registry checks it as a kind registers).
    RESOURCE_FIELD: ClassVar[str] = ""
    OWN_TARGET_FIELDS: ClassVar[tuple[str, ...]] = ()

    def destination_urls(self) -> list[str]:
        """Every address this step sends to: its set `DestinationUrl` fields
        (`openmagpie_schema.urls`), which every save checks against where the
        server may connect. None for a kind with no address of its own."""
        return list(destination_urls(self))

    def redacted_dump(self) -> dict[str, Any]:
        raise NotImplementedError(
            f"{type(self).__name__} must implement redacted_dump() (no safe default: the fallback would leak secrets)"
        )

    def summary(self) -> WatchActionConfigSummary:
        raise NotImplementedError(f"{type(self).__name__} must implement summary()")

    def merge_preserving(self, prior: WatchActionConfigBase) -> WatchActionConfigBase:
        """Edit round-trip: return self with state that must NOT reset on
        an edit, carried from `prior` (e.g. a webhook's masked secret). No
        safe default: a silent passthrough would corrupt secrets to the
        redaction sentinel."""
        raise NotImplementedError(
            f"{type(self).__name__} must implement merge_preserving() (no safe default: would corrupt secrets)"
        )

    def has_masked_secret(self) -> bool:
        """Whether this config still carries a masked secret (the operator
        left a redaction sentinel in place). Default False ; a kind with no
        secrets never does. The core's write path uses this to refuse a
        masked secret on a new step (no prior to restore it from);
        secret-bearing kinds override it."""
        return False

    def resource(self) -> ActionResource | None:
        """The resource this step points at (its kind and id), or None when it
        points at none (a delivery step sending to its own URL, or a kind that
        never does). A kind whose config can point at one overrides this; the
        server records it beside the step."""
        return None

    def input_map(self) -> Mapping[str, InputRef]:
        """What the step takes in for each item, key -> an item field or another
        step's output (`_inputs`). Empty by default: the item as it is."""
        return {}

    def input_loc(self, key: str) -> tuple[str | int, ...]:
        """Where input `key` of `input_map` is in the config, as Pydantic's
        errors place it: `(INPUT_MAP_FIELD, key)` for a map; a kind that keeps
        its inputs in a list says its place."""
        return (self.INPUT_MAP_FIELD, key)

    # Output fields (the named values a step's runs produce for later steps
    # to take, `{"step": <id>, "field": <name>}`): none here. A kind with some
    # is built on `OutputFieldsConfigBase`, which has it say both.

    def output_fields(self) -> list[str]:
        """The output fields this step declares, by name. None here."""
        return []

    @classmethod
    def output_values(cls, result: dict[str, Any], /) -> dict[str, Any]:
        """What one of its runs produced, by output field name. None here."""
        return {}

    @classmethod
    def has_output_fields(cls) -> bool:
        """Whether its kind produces output fields (it's an `OutputFieldsConfigBase`)."""
        return issubclass(cls, OutputFieldsConfigBase)


class OutputFieldsConfigBase(WatchActionConfigBase):
    """A step kind whose runs produce output fields (an Extract's `fields`):
    named values later steps take (`{"step": <id>, "field": <name>}`). Being
    built on this is what makes a kind one with output fields; it says both
    what a step declares and what one run produced."""

    @abstractmethod
    def output_fields(self) -> list[str]:
        """The names this step declares, known before it runs (the input
        picker, the save checks, an export's header)."""

    @classmethod
    @abstractmethod
    def output_values(cls, result: dict[str, Any], /) -> dict[str, Any]:
        """One run's values by output field name, read off its `result`.
        Read only the values, so a result field a newer version changes (one
        this version can't validate) doesn't hide them."""
