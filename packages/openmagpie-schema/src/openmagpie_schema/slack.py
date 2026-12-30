"""Pure wire schemas for Slack: a Slack connection's settings
(`SlackSettings`, a workspace through its app's bot token), and what it
lists, the channels its bot can post to (`GET
/v1/connections/{id}/slack-channels`), for a Slack step's channel picker,
and the Slack app to make for one (`GET /v1/slack/app`)."""

from __future__ import annotations

from typing import ClassVar

from pydantic import BaseModel, Field, field_validator

from .connection_fields import check_key_text, check_service_address
from .connections import (
    CONNECTION_ADDRESS_MAX,
    CONNECTION_SECRET_MAX,
    ConnectionKind,
    ConnectionSettingsBase,
)
from .masking import REDACTED

# Slack's Web API, where a Slack connection's calls go unless its settings
# name another (GovSlack's is https://slack-gov.com/api).
SLACK_API_URL = "https://slack.com/api"
# What a bot token starts with (a Slack app's Bot User OAuth Token).
SLACK_BOT_TOKEN_PREFIX = "xoxb-"

# The longest channel id and name kept from Slack's answer (Slack's own are
# far shorter: an id is ~11 characters, a name at most 80).
SLACK_CHANNEL_ID_MAX = 64
SLACK_CHANNEL_NAME_MAX = 255


class SlackSettings(ConnectionSettingsBase):
    """A Slack workspace, through the bot token of a Slack app installed in
    it (made from OpenMagpie's manifest), used to post to its channels, and
    Slack's API address (https://slack.com/api unless set)."""

    KIND: ClassVar[ConnectionKind] = ConnectionKind.SLACK
    LABEL: ClassVar[str] = "Slack"
    SECRET_FIELDS: ClassVar[tuple[str, ...]] = ("bot_token",)
    ADDRESS_FIELD: ClassVar[str] = "api_url"
    FIELD_WORDS: ClassVar[dict[str, str]] = {"api_url": "API address", "bot_token": "bot token"}

    api_url: str = Field(default=SLACK_API_URL, max_length=CONNECTION_ADDRESS_MAX)
    bot_token: str = Field(min_length=1, max_length=CONNECTION_SECRET_MAX, repr=False)

    @field_validator("api_url")
    @classmethod
    def _check_api_url(cls, v: str) -> str:
        """Where Slack's API is (a method's name is added to the end): no
        sign-in in it, and nothing after `#` or `?`."""
        return check_service_address(
            v,
            what="the API address",
            sign_in="leave the username and password out of the API address; Slack uses the bot token. "
            f"Use just its API address, like {SLACK_API_URL}",
            extras=f"use just Slack's API address, like {SLACK_API_URL}, without # or ?",
        )

    @field_validator("bot_token")
    @classmethod
    def _check_bot_token(cls, v: str) -> str:
        """A bot token as Slack shows it (masked, one sent back keeps the saved one)."""
        v = v.strip()
        if not v:
            raise ValueError("the bot token is empty")
        if v != REDACTED and (not v.startswith(SLACK_BOT_TOKEN_PREFIX) or v == SLACK_BOT_TOKEN_PREFIX):
            raise ValueError(
                f"use the app's Bot User OAuth Token (it starts with {SLACK_BOT_TOKEN_PREFIX}), "
                "from OAuth & Permissions in the app's settings"
            )
        return check_key_text(v, words=cls.secret_words())


class SlackChannel(BaseModel):
    """One channel as Slack lists it: its id (what a step posts to), its
    name without `#`, whether it's private, and whether the bot is in it
    (it posts only where it's in: a public one it isn't in is invited to
    first; a private one it can see, it's in)."""

    id: str = Field(min_length=1, max_length=SLACK_CHANNEL_ID_MAX)
    name: str = Field(max_length=SLACK_CHANNEL_NAME_MAX)
    is_private: bool = False
    is_member: bool = False


class SlackChannelListResponse(BaseModel):
    """`GET /v1/connections/{id}/slack-channels`: the workspace's channels
    the bot can see, by name; `complete` false when the list stopped short
    (very many channels, or Slack slow to page), so a client lets a channel
    id be entered too."""

    items: list[SlackChannel] = Field(default_factory=list)
    complete: bool


class SlackAppResponse(BaseModel):
    """`GET /v1/slack/app`: Slack's Create New App page with OpenMagpie's
    app manifest filled in (`create_url`, always https://api.slack.com),
    where the person picks the workspace and creates it, and the name the
    app's bot goes by there (`bot_name`, for `/invite @<it>`)."""

    create_url: str
    bot_name: str
