"""The slack kind: delivery to a Slack channel, or to a user, through a
Slack connection.

Each item becomes a card in a message the connection's app posts: the
step's message line, the item's title linked to it, and the fields its
`fields` list names, each as `Label: value` in the list's order (a list, as
a map's keys aren't kept in order once saved). A digest is one
message of cards. Where it posts is a saved Slack connection
(`connection_id`, its bot token read from the vault at send time) and its
`recipient`: a channel of its workspace or one of its users (the post goes
to the app's messages with them), by id, with its name as Slack gave it
when the step was saved. No secret is in a step's config.
"""

from __future__ import annotations

from typing import Annotated, Any, ClassVar, Literal, cast

from pydantic import BaseModel, Field, field_validator, model_validator

from openmagpie_schema.text import StoredStr
from openmagpie_schema.watch_enums import ActionResourceKind, WatchActionKind

from ..slack import (
    SLACK_CHANNEL_NAME_MAX,
    SLACK_USER_NAME_MAX,
    SlackRecipientKind,
    is_channel_id,
    is_dm_id,
    is_user_id,
)
from ._delivery import DeliveryConfigBase
from ._inputs import InputKey, InputRef, MissingInput
from .base import RESOURCE_ID_MAX, ActionResource, WatchActionConfigBase, WatchActionConfigSummary

# A refusal's code as Slack writes one: what a run keeps of it.
SLACK_REFUSAL_MAX_LENGTH = 100

# The most fields a card shows, and the longest message line above the cards.
SLACK_FIELDS_MAX = 10
SLACK_MESSAGE_MAX = 300
# The description of a recipient's `name`: the server fills it.
_NAME_FILLED = "Its name when the step was last saved: the server fills it, what a client sends is replaced."


def _stripped(v: object) -> object:
    return v.strip() if isinstance(v, str) else v


class SlackChannelRecipient(BaseModel):
    """A channel of the connection's workspace, by id (the connection's app
    must be in it), and its name as Slack gave it when the step was saved."""

    kind: Literal[SlackRecipientKind.CHANNEL]
    id: str = Field(description="The channel's id as Slack lists it (it starts with C or G).")
    name: StoredStr = Field(
        default="", max_length=SLACK_CHANNEL_NAME_MAX, description=_NAME_FILLED, json_schema_extra={"readOnly": True}
    )

    # Forbid, not ignore as `auth` does: a recipient an older reader can't
    # fit reads as unreadable (`config_unreadable`) without failing the
    # watch, while ignore would let that reader's edit drop a setting added
    # later, which nothing guards inside `recipient`.
    model_config = {"extra": "forbid", "hide_input_in_errors": True}

    @field_validator("id", "name", mode="before")
    @classmethod
    def _strip(cls, v: object) -> object:
        return _stripped(v)

    @field_validator("id")
    @classmethod
    def _check_id(cls, v: str) -> str:
        if is_channel_id(v):
            return v
        if is_user_id(v):
            raise ValueError("that's a person's id: use `kind: user`")
        if is_dm_id(v):
            raise ValueError("that's a direct message's id: use `kind: user` with the person's id")
        raise ValueError("use the channel's id as Slack lists it (it starts with C or G), not its name")

    def label(self) -> str:
        """The channel as a person reads it: `#name`, or its id while its name isn't known."""
        return f"#{self.name}" if self.name else f"channel {self.id}"


class SlackUserRecipient(BaseModel):
    """One of the workspace's users, by id (the post goes to the app's
    messages with them), and the name people saw them by when the step was
    saved."""

    kind: Literal[SlackRecipientKind.USER]
    id: str = Field(description="The person's id as Slack lists it (it starts with U or W).")
    name: StoredStr = Field(
        default="", max_length=SLACK_USER_NAME_MAX, description=_NAME_FILLED, json_schema_extra={"readOnly": True}
    )

    model_config = {"extra": "forbid", "hide_input_in_errors": True}  # as `SlackChannelRecipient`'s

    @field_validator("id", "name", mode="before")
    @classmethod
    def _strip(cls, v: object) -> object:
        return _stripped(v)

    @field_validator("id")
    @classmethod
    def _check_id(cls, v: str) -> str:
        if is_user_id(v):
            return v
        if is_channel_id(v):
            raise ValueError("that's a channel's id: use `kind: channel`")
        if is_dm_id(v):
            raise ValueError("that's a direct message's id: give the person's id (it starts with U or W)")
        raise ValueError("use the person's id as Slack lists it (it starts with U or W), not their name")

    def label(self) -> str:
        """The user as a person reads them: `@name`, or their id while their name isn't known."""
        return f"@{self.name}" if self.name else f"person {self.id}"


# Where a Slack step posts: one channel or one user, told apart by `kind`.
SlackRecipient = Annotated[SlackChannelRecipient | SlackUserRecipient, Field(discriminator="kind")]


class SlackField(BaseModel):
    """One line of a card: its label and the input that fills it (`_inputs`:
    an item field, `"score"`, or another step's output, `{"step": <id>,
    "field": "company"}`)."""

    label: InputKey
    input: InputRef

    model_config = {"extra": "forbid"}


class SlackConfig(DeliveryConfigBase):
    """Config for a WatchAction with kind == 'slack'.

    Posts through Slack connection `connection_id` to its `recipient`: one
    of its workspace's channels (`{"kind": "channel", "id": "C0123ABCD"}`;
    the connection's app must be in it) or one of its users (`{"kind":
    "user", "id": "U0123ABCD"}`, in the app's messages with them). The
    recipient's `name` is as Slack gave it when the step was last saved,
    for showing the step: the server fills it (what a client sends is
    replaced), keeping the saved one for the same recipient. `message` is an
    optional line above the cards. `fields` lists each line a card shows, in
    order: its label and the input that fills it (`SlackField`: `[{"label":
    "Points", "input": "score"}]`); an item lacking one leaves its line out.
    The title linked to the item is on every card, not a field.
    `delivery` / `digest_interval_seconds` (from the base) pick instant vs
    batched."""

    CONFIG_KIND: ClassVar[str] = WatchActionKind.SLACK.value
    INPUT_MAP_FIELD: ClassVar[str] = "fields"

    connection_id: StoredStr = Field(description="The Slack connection to post through.")
    recipient: SlackRecipient = Field(description="The channel or the person to post to.")
    message: StoredStr = Field(default="", max_length=SLACK_MESSAGE_MAX)
    fields: list[SlackField] = Field(default_factory=list, max_length=SLACK_FIELDS_MAX)

    model_config = {"extra": "ignore", "hide_input_in_errors": True}

    @field_validator("connection_id")
    @classmethod
    def _check_connection_id(cls, v: str) -> str:
        if not 0 < len(v) <= RESOURCE_ID_MAX:
            raise ValueError("`connection_id` isn't a Slack connection's id; pick one of the account's")
        return v

    @field_validator("recipient", mode="before")
    @classmethod
    def _check_recipient_kind(cls, v: object) -> object:
        """A recipient it can't tell the kind of is refused in its own words,
        before the union's (which would name its tags as Python writes them)."""
        kinds = " or ".join(f"`{kind.value}`" for kind in SlackRecipientKind)
        if not isinstance(v, dict):
            raise ValueError(f"give the recipient as an object: its `kind` ({kinds}) and `id`")
        if cast("dict[str, object]", v).get("kind") not in {kind.value for kind in SlackRecipientKind}:
            raise ValueError(f"the recipient's `kind` is {kinds} (a person is `user`)")
        return v

    @field_validator("message", mode="before")
    @classmethod
    def _strip(cls, v: object) -> object:
        return _stripped(v)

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
        return WatchActionConfigSummary(detail=f"Slack {self.recipient.label()} ({self.delivery_label()})")

    def merge_preserving(self, prior: WatchActionConfigBase) -> SlackConfig:
        """Nothing masked to restore: the server settles the recipient's
        `name` before the save (kept for the same recipient, or as Slack
        gives it now)."""
        return self


class SlackResult(BaseModel):
    """Result a slack run writes to WatchActionRun.result: the HTTP status
    of the post, and Slack's code when it refused it (`error`, cut to
    SLACK_REFUSAL_MAX_LENGTH: `not_in_channel`, `channel_not_found`, `user_not_found`, ...).
    `missing`: the inputs from other steps it went without (their lines
    left out), and why."""

    http_status: int
    error: str = Field(default="", max_length=SLACK_REFUSAL_MAX_LENGTH)
    missing: list[MissingInput] = Field(default_factory=list)
