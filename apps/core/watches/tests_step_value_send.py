"""A delivery sends the step values its map names, read off those steps' runs
for the posts it's sending: ONE query per send (the batch's posts, only the
mapped steps), none when the map names no step. A value whose step has no
finished run for the post goes out null, with the reason on the run's
result; one the step ran and left empty is sent as it is."""

from typing import Any

import ulid
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.services import UserProfileService
from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, FeedItem
from openmagpie_schema.watch_actions import LogConfig, MissingReason, MissingValue, StepValue, WebhookConfig
from openmagpie_schema.watch_enums import DeliveryCadence
from watches.actions._values import missing_values, resolve
from watches.actions.log import LogAction
from watches.actions.webhook import _build_payload
from watches.models import WatchAction, WatchActionRun
from watches.operations.run_inputs import build_run_inputs, step_outcomes, within_bytes

URL = "https://h.example.com/x"


class StepValueSendTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="stepvaluesend@example.com", password="Str0ng-Passw0rd!").run()
        profile = UserProfileService.Global.primary_for_user(user_id=str(user.id))
        assert profile is not None
        self.account_id = str(profile.account_id)
        self.watch_id = ulid.ulid()
        self.path_id = ulid.ulid()
        self.feed = Feed.objects.create(account_id=self.account_id, user_id=ulid.ulid(), kind="rss", name="f")
        fields = [{"name": "company", "description": "c"}, {"name": "role", "description": "r"}]
        self.extract = self._step("extract", {"fields": fields}, rank=0)

    def _step(self, kind: str, config: dict[str, Any], *, rank: int) -> WatchAction:
        return WatchAction.objects.create(
            account_id=self.account_id, path_id=self.path_id, kind=kind, config=config, rank=rank
        )

    def _post(self, title: str) -> FeedItem:
        return FeedItem.objects.create(
            account_id=self.account_id,
            feed_id=self.feed.id,
            source_kind="rss",
            external_id=title,
            occurred_at=timezone.now(),
            data={"title": title},
        )

    def _run(self, step: WatchAction, post: FeedItem, *, state: str = "succeeded", result: Any = None):
        return WatchActionRun.objects.create(
            account_id=self.account_id,
            watch_id=self.watch_id,
            action_id=step.id,
            kind=step.kind,
            feed_item_id=post.id,
            state=state,
            scheduled_at=timezone.now(),
            result=result or {},
        )

    def _webhook(self, fields: dict[str, Any]) -> WatchAction:
        return self._step("webhook", {"url": URL, "fields": fields}, rank=1)

    def _pairs(self, delivery: WatchAction, posts: list[FeedItem]):
        return [(self._run(delivery, post, state="pending"), post) for post in posts]

    def _extracted(self, post: FeedItem, values: dict[str, str]) -> None:
        self._run(self.extract, post, result={"extracted": values, "status": "complete"})

    def test_a_send_reads_the_mapped_steps_runs_in_one_query_and_sends_them(self) -> None:
        webhook = self._webhook({"title": "title", "who": {"step": str(self.extract.id), "field": "company"}})
        posts = [self._post("a"), self._post("b"), self._post("c")]
        for post, company in zip(posts, ["Acme", "Beta", ""], strict=True):
            self._extracted(post, {"company": company, "role": "x"})
        pairs = self._pairs(webhook, posts)
        with CaptureQueriesContext(connection) as queries:
            outcomes = step_outcomes(webhook, pairs)
        self.assertEqual(len(queries), 1)
        items, context = build_run_inputs(
            pairs, watch_id=self.watch_id, delivery=DeliveryCadence.DIGEST, outcomes=outcomes
        )
        config = WebhookConfig.model_validate(webhook.config)
        sent = [entry.item for entry in _build_payload(webhook, config, items, context).items]
        # In the batch's order; an empty extracted value is a real answer, sent as is.
        self.assertEqual(
            sent, [{"title": "a", "who": "Acme"}, {"title": "b", "who": "Beta"}, {"title": "c", "who": ""}]
        )
        self.assertEqual(missing_values(items, config.fields), [])

    def test_no_query_when_the_map_names_no_step(self) -> None:
        webhook = self._webhook({"title": "title"})
        pairs = self._pairs(webhook, [self._post("a")])
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(step_outcomes(webhook, pairs), {})
        self.assertEqual(len(queries), 0)

    def test_a_value_with_no_finished_run_goes_out_null_with_why(self) -> None:
        webhook = self._webhook({"who": {"step": str(self.extract.id), "field": "company"}})
        not_run, waiting, failed, added_since = (self._post(t) for t in ["n", "w", "f", "a"])
        self._run(self.extract, waiting, state="pending")
        self._run(self.extract, failed, state="errored")
        self._extracted(added_since, {"role": "x"})  # ran before `company` was a field
        pairs = self._pairs(webhook, [not_run, waiting, failed, added_since])
        items, _ = build_run_inputs(
            pairs, watch_id=self.watch_id, delivery=DeliveryCadence.DIGEST, outcomes=step_outcomes(webhook, pairs)
        )
        config = WebhookConfig.model_validate(webhook.config)
        self.assertEqual([resolve(item, config.fields)[0] for item in items], [{"who": None}] * 4)
        step = str(self.extract.id)
        # Tallied per value and reason, so a big digest's result stays small.
        self.assertEqual(
            missing_values(items, config.fields),
            [
                MissingValue(key="who", step=step, field="company", reason=MissingReason.NOT_RUN, posts=2),
                MissingValue(key="who", step=step, field="company", reason=MissingReason.FAILED),
                MissingValue(key="who", step=step, field="company", reason=MissingReason.NO_VALUE),
            ],
        )

    def test_the_log_records_what_it_went_without(self) -> None:
        log = self._step("log", {"fields": {"who": {"step": str(self.extract.id), "field": "company"}}}, rank=1)
        pairs = self._pairs(log, [self._post("a")])
        items, context = build_run_inputs(
            pairs, watch_id=self.watch_id, delivery=DeliveryCadence.INSTANT, outcomes=step_outcomes(log, pairs)
        )
        result = LogAction().run(log, items=items, context=context).result
        self.assertEqual(result["missing"][0]["reason"], "not_run")
        self.assertEqual(
            LogConfig.model_validate(log.config).fields["who"], StepValue(step=str(self.extract.id), field="company")
        )

    def test_a_slices_byte_budget_counts_the_step_values(self) -> None:
        webhook = self._webhook({"who": {"step": str(self.extract.id), "field": "company"}})
        posts = [self._post("a"), self._post("b")]
        for post in posts:
            self._extracted(post, {"company": "x" * 200})
        pairs = self._pairs(webhook, posts)
        outcomes = step_outcomes(webhook, pairs)
        # Room for both posts' own data, but not with their step values too.
        self.assertEqual(len(within_bytes(pairs, 150)), 2)
        self.assertEqual(len(within_bytes(pairs, 150, outcomes)), 1)
        self.assertEqual(len(within_bytes(pairs, 600, outcomes)), 2)
