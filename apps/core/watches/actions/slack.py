"""SlackAction: post feed items to a Slack channel or user (kind=`slack`).

A message of cards goes to the step's `recipient`, a channel or a user (in
the app's messages with them), through its Slack connection. The post itself is the integration's (`SlackPost`): where it
goes and with which token (read at send time), the message's shape, and
what Slack's answer means. The step keeps the run: what each card shows
(the item's title and link, its inputs as fields), its words for each
outcome (`run_messages`), `HttpDeliveryAction`'s run, and
`_http_delivery`'s attempt. Slack refuses with a 200, so a refusal is read
in the answer (`answer_refusal`); one of the bot token makes its connection
due for a check. A save names each Slack step's recipient first
(`prepare_for_save`). Delivery is at least once (`SlackPost`).
"""

from __future__ import annotations

from typing import Any

import httpx

from integrations.slack.message import SlackCard, SlackMessage
from integrations.slack.operations.names import Recipient, RecipientNames, SlackNamesOperation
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
    """Posts items to a Slack channel or user as cards."""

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
            channel=config.recipient.id,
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
        """Each Slack step of a save with its recipient's `name`: kept from
        the saved step when it posts to the same recipient and has a name;
        else as Slack gives it now (`SlackNamesOperation`, bounded), empty
        when Slack says it's gone, and the saved one, if any, when Slack
        doesn't answer. What the client sent is replaced. It calls Slack, so
        it's run before a save takes any lock."""
        configs = [(step, _config_of(step), saved) for step, saved in steps]
        asked = [_recipient(config) for _, config, saved in configs if not _kept_name(config, saved)]
        found = SlackNamesOperation(account_id, asked).run() if asked else RecipientNames()
        return [_named(step, config, saved, found) for step, config, saved in configs]


def _config_of(step: WatchActionInput) -> SlackConfig:
    if not isinstance(step, SlackActionInput):
        raise ValueError(f"a Slack step's save was handed a {step.kind!r} step")
    return step.config


def _recipient(config: SlackConfig) -> Recipient:
    return Recipient(config.connection_id, config.recipient.kind, config.recipient.id)


def _kept_name(config: SlackConfig, saved: WatchActionConfigBase | None) -> str:
    """The saved step's name for the recipient, when it posts to the same one."""
    if not isinstance(saved, SlackConfig) or _recipient(saved) != _recipient(config):
        return ""
    return saved.recipient.name


def _named(
    step: WatchActionInput, config: SlackConfig, saved: WatchActionConfigBase | None, found: RecipientNames
) -> WatchActionInput:
    recipient = _recipient(config)
    if recipient in found.named:
        name = found.named[recipient]
    elif recipient in found.gone:
        name = ""
    else:
        name = _kept_name(config, saved)
    named = config.recipient.model_copy(update={"name": name})
    return step.model_copy(update={"config": config.model_copy(update={"recipient": named})})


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
    PostRefusal.RECIPIENT_GONE: AnswerRefusal(WatchActionRunState.ERRORED, run_messages.SLACK_RECIPIENT_GONE),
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
