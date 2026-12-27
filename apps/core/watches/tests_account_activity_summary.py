"""Activity across an account's watches, its summary: `GET /v1/activity/summary`
counts what the lists list, with each watch's share and the account's setup;
and the Activity indexes' conditions, held to their reads."""

from __future__ import annotations

from unittest import mock
from zoneinfo import ZoneInfo

import ulid
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from openmagpie_schema.watch import ActivityFigures
from openmagpie_schema.watch_enums import ActivityList
from watches.actions import registry as actions_registry
from watches.actions.protocol import ActionRole
from watches.models import WatchActionRun
from watches.services.runs import WatchActionRunService

from .tests_account_activity import HOUR, LOG, RUN, _Watches

UTC_ZONE = ZoneInfo("UTC")


class ActivitySummaryTests(_Watches):
    def _summary(self, query: str = "") -> dict:
        resp = self.client.get(f"/v1/activity/summary?{query}")
        self.assertEqual(resp.status_code, 200, resp.content)
        return resp.json()

    def test_the_figures_match_the_lists(self) -> None:
        self._through()
        self._through()
        self._through(delivered=False)
        self._run(self.filter, RUN.GATED)
        self._run(self.webhook, RUN.FAILED, attempts=3)
        self._run(self.log, RUN.SUCCEEDED)
        figures = self._summary()["figures"]
        # Two webhook sends and one log line: the log delivers too.
        self.assertEqual(figures, {"entered": 5, "filtered_out": 1, "delivered": 3, "failed": 1, "waiting": 1})
        for stage in ("entered", "filtered_out", "delivered", "failed", "waiting"):
            with self.subTest(stage=stage):
                self.assertEqual(len(self._list(f"stage={stage}")["items"]), figures[stage])

    def test_a_post_enters_once_and_each_delivery_counts(self) -> None:
        first, second, hook, other_hook, log = self.fanout_steps
        item = ulid.ulid()
        for step in (first, second, hook, other_hook, log):
            self._run(step, RUN.SUCCEEDED, item=item)
        share = self._summary(f"watch={self.fanout}")["figures"]
        # Two webhooks and the log: three deliveries of one post.
        self.assertEqual((share["entered"], share["delivered"]), (1, 3))

    def test_a_plugin_filter_reads_like_a_built_in_one(self) -> None:
        class _KeywordGate:
            kind = "keyword_gate"
            role = ActionRole.FILTER

        with mock.patch.dict(actions_registry._REGISTRY, {_KeywordGate.kind: _KeywordGate()}):
            self._run(self.filter, RUN.GATED, kind=_KeywordGate.kind)
            self._run(self.filter, RUN.SUCCEEDED, kind=_KeywordGate.kind)
            figures = self._summary()["figures"]
            self.assertEqual((figures["entered"], figures["filtered_out"]), (2, 1))
            rows = self._list("stage=entered")["items"]
            self.assertEqual(sorted(row["status"] for row in rows), ["filtered_out", "passed"])
            self.assertTrue(self._summary()["setup"]["filter_step"])

    def test_a_plugin_delivery_reads_like_a_built_in_one(self) -> None:
        # Declares the role without subclassing: delivers, and has no Send a test.
        class _Sink:
            kind = "sink"
            role = ActionRole.DELIVERY

        with mock.patch.dict(actions_registry._REGISTRY, {_Sink.kind: _Sink()}):
            run = self._run(self.log, RUN.SUCCEEDED, kind=_Sink.kind)
            self.assertEqual(self._summary()["figures"]["delivered"], 1)
            self.assertEqual(self._statuses("stage=delivered"), [("delivered", str(run.action_id))])
            self.assertIsNone(actions_registry.delivery_action_for(_Sink.kind))

    def test_a_chain_edit_doesnt_rewrite_what_happened(self) -> None:
        # Sent before the Log step was added: the Log never ran for this post.
        first, second, hook, _, _ = self.fanout_steps
        item = ulid.ulid()
        for step in (first, second, hook):
            self._run(step, RUN.SUCCEEDED, item=item)
        self.assertEqual(self._summary(f"watch={self.fanout}")["figures"]["delivered"], 1)
        self.assertEqual(len(self._list(f"stage=delivered&watch={self.fanout}")["items"]), 1)

    def test_each_watch_with_something_has_its_share(self) -> None:
        self._through()
        self._run(self.log, RUN.ERRORED)
        shares = {row["name"]: row["figures"] for row in self._summary()["watches"]}
        self.assertEqual(shares["Hiring"]["delivered"], 1)
        self.assertEqual(shares["Logs"]["failed"], 1)
        self.assertEqual(self._summary(f"watch={self.logs}")["figures"]["delivered"], 0)

    def test_a_watch_with_nothing_is_left_out_unless_asked_for(self) -> None:
        self._through()
        self.assertEqual([row["name"] for row in self._summary()["watches"]], ["Hiring"])
        asked = self._summary(f"watch={self.logs}")["watches"]
        self.assertEqual([(row["name"], row["figures"]["delivered"]) for row in asked], [("Logs", 0)])

    def test_a_watch_whose_runs_in_the_range_only_passed_is_left_out(self) -> None:
        # Came in before the range, passed its filter in it: nothing it did is
        # on a list in the range, so it has no row (not one of zeros).
        run = self._run(self.filter, RUN.SUCCEEDED, ago=10 * 24 * HOUR)
        WatchActionRun.objects.filter(id=run.id).update(completed_at=timezone.now() - HOUR)
        self.assertEqual(self._summary()["watches"], [])

    def test_setup_says_what_the_account_has(self) -> None:
        setup = self._summary()["setup"]
        self.assertEqual(
            setup,
            {
                "feed": False,
                "watch": True,
                "step": True,
                "live_watch": True,
                "filter_step": True,
                "delivery_step": True,
                "activity": False,
            },
        )
        self._run(self.log, RUN.SUCCEEDED)
        self.assertTrue(self._summary()["setup"]["activity"])

    def test_a_watch_counts_as_a_step_only_once_it_has_one(self) -> None:
        other = SignupOperation(email="first-run@example.com", password="Str0ng-Passw0rd!").run()
        client = APIClient()
        client.force_authenticate(user=other)
        resp = client.post("/v1/watches", {"name": "Empty", "feed_ids": [], "actions": []}, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        setup = client.get("/v1/activity/summary").json()["setup"]
        self.assertEqual((setup["watch"], setup["step"]), (True, False))
        resp = client.post(f"/v1/watches/{resp.json()['id']}/actions", LOG, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        setup = client.get("/v1/activity/summary").json()["setup"]
        # A log step: a step and a delivery, not a filter.
        self.assertEqual((setup["step"], setup["filter_step"], setup["delivery_step"]), (True, False, True))

    def test_another_accounts_watch_is_a_404(self) -> None:
        other = SignupOperation(email="other@example.com", password="Str0ng-Passw0rd!").run()
        client = APIClient()
        client.force_authenticate(user=other)
        resp = client.get(f"/v1/activity/summary?watch={self.logs}")
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp.json()["error"], "not_found")

    def test_a_bad_range_is_a_400_under_its_param(self) -> None:
        resp = self.client.get("/v1/activity/summary?window=forever")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("window", resp.json())


class ActivityIndexTests(_Watches):
    def test_the_queue_index_covers_exactly_the_waiting_reads(self) -> None:
        # The planner only uses a partial index whose condition the query
        # implies: if the waiting reads and the index's condition drift
        # apart, they silently fall back to a scan. Held together here.
        index = next(i for i in WatchActionRun._meta.indexes if i.name == "watchrun_acct_queue_idx")
        assert index.condition is not None
        self.assertEqual(dict(index.condition.children), {"completed_at__isnull": True})
        svc = WatchActionRunService(account_id=self.webhook.account_id)
        with CaptureQueriesContext(connection) as page:
            svc.queue_page(limit=1)
        with CaptureQueriesContext(connection) as counts:
            svc.activity_counts(since=timezone.now() - HOUR, until=None)
        self.assertIn('"completed_at" IS NULL', page.captured_queries[0]["sql"])
        self.assertIn('"completed_at" IS NULL', counts.captured_queries[-1]["sql"])

    def test_the_finished_index_covers_exactly_the_finished_reads(self) -> None:
        # Partial on finished runs: every read of it must imply that (a range
        # on when the run finished), or the planner can't use it.
        index = next(i for i in WatchActionRun._meta.indexes if i.name == "watchrun_acct_state_kind_idx")
        assert index.condition is not None
        self.assertEqual(dict(index.condition.children), {"completed_at__isnull": False})
        svc = WatchActionRunService(account_id=self.webhook.account_id)
        since = timezone.now() - HOUR
        with CaptureQueriesContext(connection) as reads:
            for listed in ActivityList:
                if listed != ActivityList.WAITING:
                    svc.activity_page(listed, since=since, until=None, limit=1)
            svc.activity_counts(since=since, until=None)
            svc.activity_series(since=since, until=timezone.now(), tz=UTC_ZONE)
        # Every read but entered's (which asks for no prior run instead).
        finished = [q["sql"] for q in reads.captured_queries if "\"prior_run_id\" = ''" not in q["sql"]]
        finished = [sql for sql in finished if '"state"' in sql]
        self.assertEqual(len(finished), 5)  # three lists' pages, the counts, the series
        for sql in finished:
            self.assertIn('"completed_at" >=', sql)

    def test_every_list_is_a_figure(self) -> None:
        # The figures are built by each list's name: a list with no field (or
        # a field with no list) would be dropped, not counted.
        self.assertEqual(set(ActivityFigures.model_fields), {listed.value for listed in ActivityList})

    def test_the_entered_index_covers_exactly_the_entered_reads(self) -> None:
        # Partial on runs with no prior run: the entered page, counts and
        # series must each ask for that, over a range on when runs were created.
        index = next(i for i in WatchActionRun._meta.indexes if i.name == "watchrun_acct_entered_idx")
        assert index.condition is not None
        self.assertEqual(dict(index.condition.children), {"prior_run_id": ""})
        svc = WatchActionRunService(account_id=self.webhook.account_id)
        now = timezone.now()
        with CaptureQueriesContext(connection) as reads:
            svc.activity_page(ActivityList.ENTERED, since=now - HOUR, until=None, limit=1)
            svc.activity_counts(since=now - HOUR, until=None)
            svc.activity_series(since=now - HOUR, until=now, tz=UTC_ZONE)
        entered = [q["sql"] for q in reads.captured_queries if '"prior_run_id"' in q["sql"]]
        self.assertEqual(len(entered), 3)
        for sql in entered:
            self.assertIn("\"prior_run_id\" = ''", sql)
            self.assertIn('"created_at" >=', sql)
