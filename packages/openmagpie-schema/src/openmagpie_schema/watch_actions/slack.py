"""The slack kind: delivery to a Slack channel through a Slack connection.

Each item becomes a card in a message the connection's app posts: the
step's message line, the item's title linked to it, and the fields its
`fields` list names, each as `Label: value` in the list's order (a list, as
a map's keys aren't kept in order once saved). A digest is one
message of cards. Where it posts is a saved Slack connection
(`connection_id`, its bot token read from the vault at send time) and a
channel of its workspace (`channel_id`, and its name as Slack gave it when
the step was saved, `channel_name`). No secret is in a step's config.
"""

from __future__ import annotations

import re
from typing import Any, ClassVar

from pydantic import BaseModel, Field, field_validator, model_validator

from openmagpie_schema.text import StoredStr
from openmagpie_schema.watch_enums import ActionResourceKind, WatchActionKind

from ..slack import SLACK_CHANNEL_ID_MAX, SLACK_CHANNEL_NAME_MAX
from ._delivery import DeliveryConfigBase
from ._inputs import InputKey, InputRef, MissingInput
from .base import RESOURCE_ID_MAX, ActionResource, WatchActionConfigBase, WatchActionConfigSummary

# A refusal's code as Slack writes one: what a run keeps of it.
SLACK_REFUSAL_MAX_LENGTH = 100

# The most fields a card shows, and the longest message line above the cards.
SLACK_FIELDS_MAX = 10
SLACK_MESSAGE_MAX = 300
# A channel's id as Slack writes one: C (or G, an older private channel),
# then capitals and digits (C0123ABCD). A person's (U, W) or a DM's (D) id
# isn't a channel's.
_CHANNEL_ID = re.compile(r"[CG][A-Z0-9]+")


class SlackField(BaseModel):
    """One line of a card: its label and the input that fills it (`_inputs`:
    an item field, `"score"`, or another step's output, `{"step": <id>,
    "field": "company"}`)."""

    label: InputKey
    input: InputRef

    model_config = {"extra": "forbid"}


class SlackConfig(DeliveryConfigBase):
    """Config for a WatchAction with kind == 'slack'.

    Posts to channel `channel_id` of the workspace of Slack connection
    `connection_id`; the connection's app must be in the channel. `message`
    is an optional line above the cards. `fields` lists each line a card
    shows, in order: its label and the input that fills it (`SlackField`:
    `[{"label": "Points", "input": "score"}]`); an item lacking one leaves
    its line out. The title linked to the item is on every card, not a field.
    `channel_name` is the channel's name as Slack gave it when the step was
    last saved, for showing the step: the server fills it (what a client
    sends is replaced), keeping the saved one for the same channel.
    `delivery` / `digest_interval_seconds` (from the base) pick instant vs
    batched."""

    CONFIG_KIND: ClassVar[str] = WatchActionKind.SLACK.value
    INPUT_MAP_FIELD: ClassVar[str] = "fields"

    connection_id: StoredStr = Field(description="The Slack connection to post through.")
    channel_id: str = Field(description="The channel to post to: its id as Slack lists it.")
    channel_name: StoredStr = Field(
        default="",
        max_length=SLACK_CHANNEL_NAME_MAX,
        description="The channel's name when the step was last saved: the server fills it, what a client sends is replaced.",
        json_schema_extra={"readOnly": True},
    )
    message: StoredStr = Field(default="", max_length=SLACK_MESSAGE_MAX)
    fields: list[SlackField] = Field(default_factory=list, max_length=SLACK_FIELDS_MAX)

    model_config = {"extra": "ignore", "hide_input_in_errors": True}

    @field_validator("connection_id")
    @classmethod
    def _check_connection_id(cls, v: str) -> str:
        if not 0 < len(v) <= RESOURCE_ID_MAX:
            raise ValueError("`connection_id` isn't a Slack connection's id; pick one of the account's")
        return v

    @field_validator("channel_id")
    @classmethod
    def _check_channel_id(cls, v: str) -> str:
        v = v.strip()
        if not v or len(v) > SLACK_CHANNEL_ID_MAX or not _CHANNEL_ID.fullmatch(v):
            raise ValueError("use the channel's id as Slack lists it (it starts with C or G), not its name")
        return v

    @field_validator("message", "channel_name", mode="before")
    @classmethod
    def _strip(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v

    @model_validator(mode="after")
    def _labels_once(self) -> SlackConfig:
        labels = [field.label for field in self.fields]
        if len(set(labels)) != len(labels):
            raise ValueError("each of `fields` needs a label of its own")
        return self

    def input_map(self) -> dict[str, InputRef]:
        """Each line's input by its label, in the card's order."""
        return {field.label: field.input for field in self.fields}

    def input_loc(self, key: str) -> tuple[str | int, ...]:
        """Where line `key`'s input is: its place in `fields`."""
        at = next(at for at, field in enumerate(self.fields) if field.label == key)
        return (self.INPUT_MAP_FIELD, at, "input")

    def resource(self) -> ActionResource:
        """The Slack connection it posts through."""
        return ActionResource(ActionResourceKind.SLACK_CONNECTION, self.connection_id)

    def redacted_dump(self) -> dict[str, Any]:
        return self.model_dump(mode="json")  # no secret: the bot token is the connection's

    def summary(self) -> WatchActionConfigSummary:
        return WatchActionConfigSummary(detail=f"Slack {self.channel_label()} ({self.delivery_label()})")

    def channel_label(self) -> str:
        """The channel as a person reads it: `#name`, or its id while its
        name isn't known."""
        return f"#{self.channel_name}" if self.channel_name else f"channel {self.channel_id}"

    def merge_preserving(self, prior: WatchActionConfigBase) -> SlackConfig:
        """Nothing masked to restore: the server settles `channel_name` before
        the save (kept for the same channel, or as Slack gives it now)."""
        return self


class SlackResult(BaseModel):
    """Result a slack run writes to WatchActionRun.result: the HTTP status
    of the post, and Slack's code when it refused it (`error`, cut to
    SLACK_REFUSAL_MAX_LENGTH: `not_in_channel`, `channel_not_found`, ...).
    `missing`: the inputs from other steps it went without (their lines
    left out), and why."""

    http_status: int
    error: str = Field(default="", max_length=SLACK_REFUSAL_MAX_LENGTH)
    missing: list[MissingInput] = Field(default_factory=list)
