"""`GET /v1/watches/<id>/summary`: every step's runs by state over the last
7 days (finished) and its live queue (unfinished), in a fixed number of
queries."""

from datetime import timedelta

import ulid
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from watches.models import Watch, WatchAction, WatchActionRun

FILTER = {"kind": "semantic_filter", "config": {"instructions": "coach hires", "threshold": 0.8}}
LOG = {"kind": "log", "config": {"prefix": "[s]"}}


class WatchSummaryTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="watchsummary@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _watch(self, actions: list[dict]) -> tuple[str, list[str]]:
        resp = self.client.post("/v1/watches", {"name": "w", "feed_ids": [], "actions": actions}, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        body = resp.json()
        return body["id"], [action["id"] for action in body["actions"]]

    def _run(self, watch_id: str, action_id: str, state: str, *, completed_ago: timedelta | None = None) -> None:
        watch = Watch.objects.get(id=watch_id)
        WatchActionRun.objects.create(
            account_id=watch.account_id,
            watch_id=watch_id,
            action_id=action_id,
            kind=WatchAction.objects.get(id=action_id).kind,  # a run is of its step's kind (a step's kind is fixed)
            feed_item_id=ulid.ulid(),
            state=state,
            scheduled_at=timezone.now(),
            completed_at=None if completed_ago is None else timezone.now() - completed_ago,
        )

    def _summary(self, watch_id: str) -> dict:
        resp = self.client.get(f"/v1/watches/{watch_id}/summary")
        self.assertEqual(resp.status_code, 200, resp.content)
        return resp.json()

    def test_counts_each_step_by_state_in_chain_order(self) -> None:
        watch_id, (judge, deliver) = self._watch([FILTER, LOG])
        hour = timedelta(hours=1)
        for state in ("succeeded", "succeeded", "gated", "errored"):
            self._run(watch_id, judge, state, completed_ago=hour)
        self._run(watch_id, deliver, "succeeded", completed_ago=hour)

        body = self._summary(watch_id)
        self.assertEqual([step["id"] for step in body["steps"]], [judge, deliver])
        self.assertEqual(body["steps"][0]["finished"], {"succeeded": 2, "gated": 1, "errored": 1})
        self.assertEqual(body["steps"][1]["finished"], {"succeeded": 1})

    def test_finished_is_the_last_seven_days_and_the_queue_is_now(self) -> None:
        watch_id, (step,) = self._watch([LOG])
        self._run(watch_id, step, "succeeded", completed_ago=timedelta(days=6))
        self._run(watch_id, step, "succeeded", completed_ago=timedelta(days=8))  # out of range
        self._run(watch_id, step, "pending")
        self._run(watch_id, step, "running")
        self._run(watch_id, step, "failed")  # still retrying: no completion time
        self._run(watch_id, step, "failed", completed_ago=timedelta(hours=1))  # gave up: finished

        (counts,) = self._summary(watch_id)["steps"]
        self.assertEqual(counts["finished"], {"succeeded": 1, "failed": 1})
        self.assertEqual(counts["unfinished"], {"pending": 1, "running": 1, "failed": 1})

    def test_a_step_with_no_runs_is_listed_empty(self) -> None:
        watch_id, (step,) = self._watch([LOG])
        body = self._summary(watch_id)
        self.assertEqual(body["steps"], [{"id": step, "finished": {}, "unfinished": {}}])
        self.assertEqual(body["window"], "7d")
        self.assertIsNone(body["until"])

    def test_the_window_is_chosen_with_a_default_of_seven_days(self) -> None:
        watch_id, (step,) = self._watch([LOG])
        self._run(watch_id, step, "succeeded", completed_ago=timedelta(hours=30))  # yesterday-ish, not the last 24h
        day = self.client.get(f"/v1/watches/{watch_id}/summary?window=24h").json()
        self.assertEqual((day["window"], day["steps"][0]["finished"]), ("24h", {}))
        self.assertEqual(self._summary(watch_id)["steps"][0]["finished"], {"succeeded": 1})
        bad = self.client.get(f"/v1/watches/{watch_id}/summary?window=forever")
        self.assertEqual(bad.status_code, 400, bad.content)
        self.assertIn("window", bad.json())

    def test_another_accounts_watch_is_not_found(self) -> None:
        watch_id, _ = self._watch([LOG])
        other = APIClient()
        other.force_authenticate(user=SignupOperation(email="other@example.com", password="Str0ng-Passw0rd!").run())
        self.assertEqual(other.get(f"/v1/watches/{watch_id}/summary").status_code, 404)

    def test_query_count_does_not_grow_with_the_chain(self) -> None:
        def queries(watch_id: str) -> int:
            with CaptureQueriesContext(connection) as ctx:
                self._summary(watch_id)
            return len(ctx.captured_queries)

        short, (only,) = self._watch([FILTER])
        self._run(short, only, "succeeded", completed_ago=timedelta(hours=1))
        long, steps = self._watch([FILTER, FILTER, LOG, LOG, LOG])
        for step in steps:
            self._run(long, step, "succeeded", completed_ago=timedelta(hours=1))
            self._run(long, step, "pending")
        self.assertEqual(queries(short), queries(long))
