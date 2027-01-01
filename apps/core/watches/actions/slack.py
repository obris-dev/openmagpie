"""SlackAction: post feed items to a Slack channel (kind=`slack`).

A message of cards goes to the step's channel through its Slack
connection. The post itself is the integration's (`SlackPost`): where it
goes and with which token (read at send time), the message's shape, and
what Slack's answer means. The step keeps the run: what each card shows
(the item's title and link, its inputs as fields), its words for each
outcome (`run_messages`), `HttpDeliveryAction`'s run, and
`_http_delivery`'s attempt. Slack refuses with a 200, so a refusal is read
in the answer (`answer_refusal`); one of the bot token makes its connection
due for a check. A save names each Slack step's channel first
(`prepare_for_save`). Delivery is at least once (`SlackPost`).
"""

from __future__ import annotations

from typing import Any

import httpx

from integrations.slack.message import SlackCard, SlackMessage
from integrations.slack.operations.channel_names import ChannelNames, SlackChannelNamesOperation
from integrations.slack.services.connection import SlackConnectionUnavailable, UnavailableReason
from integrations.slack.services.post import PostRefusal, SlackPost
from openmagpie_schema.watch import SlackActionInput, WatchActionInput
from openmagpie_schema.watch_actions import SlackConfig, SlackResult, WatchActionConfigBase
from openmagpie_schema.watch_enums import WatchActionKind, WatchActionRunState
from watches import run_messages
from watches.models import WatchAction

from ._config import load_typed
from ._delivery_action import HttpDeliveryAction, SendTarget, TargetUnavailableError, TestReading
from ._http_delivery import AnswerRefusal, DeliveryMessages
from .protocol import ActionContext, ActionItem, ActionResult


def _answer_refusal(response: httpx.Response) -> AnswerRefusal | None:
    refusal = SlackPost.refusal(response)
    return None if refusal is None else _REFUSALS[refusal]


class SlackAction(HttpDeliveryAction[SlackConfig]):
    """Posts items to a Slack channel as cards."""

    kind = WatchActionKind.SLACK.value
    config_class = SlackConfig
    log_label = "slack"
    # Slack refuses in its answer: a run and a test read it.
    test_reads_answer = True
    answer_refusal = staticmethod(_answer_refusal)
    # A larger digest drains in slices of one message each.
    max_batch_items = SlackPost.MAX_CARDS

    def target(self, config: SlackConfig, *, account_id: str) -> SendTarget:
        try:
            post = SlackPost(account_id=account_id).target(config.connection_id)
        except SlackConnectionUnavailable as exc:
            raise TargetUnavailableError(_UNAVAILABLE[exc.reason]) from exc
        return SendTarget(
            url=post.url, method=SlackPost.METHOD, headers_for=SlackPost.headers(post), messages=_MESSAGES
        )

    def body(
        self, action: WatchAction, items: list[ActionItem], context: ActionContext, *, config: SlackConfig
    ) -> dict[str, Any]:
        window = (
            (context.window_since, context.window_until)
            if context.window_since is not None and context.window_until is not None
            else None
        )
        message = SlackMessage(
            channel=config.channel_id,
            line=config.message,
            watch_name=context.watch_name,
            cards=[_card(item, config) for item in items],
            window=window,
            window_total=context.window_total,
            test=context.is_test,
        )
        return SlackPost.body(message)

    def run(self, action: WatchAction, *, items: list[ActionItem], context: ActionContext) -> ActionResult:
        """`HttpDeliveryAction`'s run; a bot token Slack refused makes its
        connection due for a check, so it reads as refused before its turn."""
        result = super().run(action, items=items, context=context)
        if result.state == WatchActionRunState.ERRORED and result.result and SlackPost.refused_token(result.result):
            config = load_typed(action, self.config_class, log_label=self.log_label)
            if config is not None:
                SlackPost(account_id=str(action.account_id)).token_refused(config.connection_id)
        return result

    def result_for(self, http_status: int, response: httpx.Response | None) -> dict[str, Any]:
        return SlackPost.answer(http_status, response)

    def test_reading(self, result: dict[str, Any]) -> TestReading:
        """Slack's code for a refusal, when it gave one."""
        return TestReading(detail=SlackResult.model_validate(result).error or None)

    def delivered_item(self, delivery_body: dict[str, Any], /, *, key: str) -> dict[str, Any] | None:
        """What the post's card for item `key` showed: its title (and link)
        and each field line by its label."""
        return SlackPost.sent_card(delivery_body, key=key)

    def prepare_for_save(
        self, account_id: str, steps: list[tuple[WatchActionInput, WatchActionConfigBase | None]]
    ) -> list[WatchActionInput]:
        """Each Slack step of a save with its `channel_name`: kept from the
        saved step when it posts to the same channel and has a name; else as
        Slack gives it now (`SlackChannelNamesOperation`, bounded), empty
        when Slack says the channel is gone, and the saved one, if any, when
        Slack doesn't answer. What the client sent is replaced. It calls
        Slack, so it's run before a save takes any lock."""
        asked = []
        for step, saved in steps:
            config = _config_of(step)
            kept = saved.channel_name if isinstance(saved, SlackConfig) and _same_channel(config, saved) else ""
            if not kept:
                asked.append((config.connection_id, config.channel_id))
        found = SlackChannelNamesOperation(account_id, asked).run() if asked else ChannelNames()
        return [_named(step, saved, found) for step, saved in steps]


def _config_of(step: WatchActionInput) -> SlackConfig:
    if not isinstance(step, SlackActionInput):
        raise ValueError(f"a Slack step's save was handed a {step.kind!r} step")
    return step.config


def _same_channel(config: SlackConfig, saved: WatchActionConfigBase | None) -> bool:
    return (
        isinstance(saved, SlackConfig)
        and saved.connection_id == config.connection_id
        and saved.channel_id == config.channel_id
    )


def _named(step: WatchActionInput, saved: WatchActionConfigBase | None, found: ChannelNames) -> WatchActionInput:
    config = _config_of(step)
    channel = (config.connection_id, config.channel_id)
    kept = saved.channel_name if isinstance(saved, SlackConfig) and _same_channel(config, saved) else ""
    if channel in found.named:
        name = found.named[channel]
    elif channel in found.gone:
        name = ""
    else:
        name = kept
    return step.model_copy(update={"config": config.model_copy(update={"channel_name": name})})


def _card(item: ActionItem, config: SlackConfig) -> SlackCard:
    """An item's card: its own title, link and text, and its inputs (the
    step's `fields`, by label, in the step's order)."""
    data = item.data
    return SlackCard(
        title=_text(data.get("title")),
        url=_text(data.get("url")),
        text=_text(data.get("content")),
        fields=[(field.label, item.inputs.get(field.label)) for field in config.fields],
        source=item.source_label,
        key=item.key,
    )


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


# A saved Slack connection that can't be posted through, said for the run.
_UNAVAILABLE = {
    UnavailableReason.CONNECTION_GONE: run_messages.SLACK_CONNECTION_GONE,
    UnavailableReason.ADDRESS_BLOCKED: run_messages.SLACK_ADDRESS_BLOCKED,
    UnavailableReason.CONNECTION_UNUSABLE: run_messages.SLACK_CONNECTION_UNUSABLE,
}

# Slack's refusal in its answer: the run's state and words.
_REFUSALS = {
    PostRefusal.NOT_IN_CHANNEL: AnswerRefusal(WatchActionRunState.ERRORED, run_messages.SLACK_NOT_IN_CHANNEL),
    PostRefusal.CHANNEL_GONE: AnswerRefusal(WatchActionRunState.ERRORED, run_messages.SLACK_CHANNEL_GONE),
    PostRefusal.TOKEN_REFUSED: AnswerRefusal(WatchActionRunState.ERRORED, run_messages.SLACK_TOKEN_REFUSED),
    PostRefusal.SCOPE_MISSING: AnswerRefusal(WatchActionRunState.ERRORED, run_messages.SLACK_SCOPE_MISSING),
    PostRefusal.NOT_SLACK: AnswerRefusal(WatchActionRunState.ERRORED, run_messages.SLACK_NOT_SLACK),
    PostRefusal.REFUSED: AnswerRefusal(WatchActionRunState.ERRORED, run_messages.SLACK_REFUSED),
    PostRefusal.RATE_LIMITED: AnswerRefusal(WatchActionRunState.FAILED, run_messages.SLACK_RATE_LIMITED),
    PostRefusal.UNAVAILABLE: AnswerRefusal(WatchActionRunState.FAILED, run_messages.TRANSIENT),
}

# Each table has words for every reason it reads: one added without them fails here, not in a run.
if set(_UNAVAILABLE) != set(UnavailableReason) or set(_REFUSALS) != set(PostRefusal):
    raise RuntimeError("SlackAction's words don't cover every UnavailableReason and PostRefusal")


# The connection's API address refused, or not answering as Slack's API
# (Slack answers its methods with a 200, and asks to slow down with a 429).
_MESSAGES = DeliveryMessages(
    blocked=run_messages.SLACK_BLOCKED,
    redirect=run_messages.SLACK_REDIRECT,
    rejected=lambda _status: run_messages.SLACK_NOT_SLACK,
    slow_down=run_messages.SLACK_RATE_LIMITED,
)
