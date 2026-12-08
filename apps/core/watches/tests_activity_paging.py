"""An action's run list (`GET /v1/actions/<id>/activity`) pages by reading one
row past the page, so `next_cursor` is null exactly when nothing is left; and
its summary is a projection of the watch summary's counts, in two queries."""

from datetime import timedelta

import ulid
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from openmagpie_schema.watch_enums import WatchActionRunState
from watches.models import WatchAction, WatchActionRun
from watches.services.runs import WatchActionRunService

RUN = WatchActionRunState


class _ActionWithRuns(TestCase):
    """One account's watch with a log step, and runs made directly in any
    state: the setup the run list's tests share (paging here, filters in
    tests_activity_filters)."""

    def setUp(self) -> None:
        self.user = SignupOperation(email="actionruns@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        resp = self.client.post(
            "/v1/watches",
            {"name": "w", "feed_ids": [], "actions": [{"kind": "log", "config": {"prefix": "[p]"}}]},
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        self.watch_id = resp.json()["id"]
        self.action = WatchAction.objects.get(id=resp.json()["actions"][0]["id"])

    def _run(self, state: RUN | str, *, completed_ago: timedelta | None) -> str:
        """One run of the step; `completed_ago` None is a run not finished yet."""
        now = timezone.now()
        run = WatchActionRun.objects.create(
            account_id=self.action.account_id,
            watch_id=self.watch_id,
            action_id=str(self.action.id),
            kind=self.action.kind,
            feed_item_id=ulid.ulid(),
            state=state,
            scheduled_at=now,
            completed_at=None if completed_ago is None else now - completed_ago,
        )
        return str(run.id)


class ActionRunsPagingTests(_ActionWithRuns):
    """The run list's cursor and its first page's summary."""

    def _runs(self, n: int, state: RUN | str = RUN.SUCCEEDED, *, finished: bool = True) -> None:
        for _ in range(n):
            self._run(state, completed_ago=timedelta(hours=1) if finished else None)

    def _page(self, after: str | None = None) -> dict:
        url = f"/v1/actions/{self.action.id}/activity?limit=2" + (f"&after={after}" if after else "")
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200, resp.content)
        return resp.json()

    def test_an_exact_multiple_of_the_page_ends_without_a_cursor(self) -> None:
        self._runs(4)
        first = self._page()
        self.assertEqual(len(first["items"]), 2)
        second = self._page(first["next_cursor"])
        self.assertEqual(len(second["items"]), 2)
        self.assertIsNone(second["next_cursor"])  # no "Show more" onto an empty page

    def test_one_more_row_gives_a_cursor(self) -> None:
        self._runs(3)
        first = self._page()
        self.assertIsNotNone(first["next_cursor"])
        rest = self._page(first["next_cursor"])
        self.assertEqual((len(rest["items"]), rest["next_cursor"]), (1, None))

    def test_the_summary_is_the_counts_split_in_two_queries(self) -> None:
        self._runs(2, RUN.SUCCEEDED)
        self._runs(1, RUN.GATED)
        self._runs(1, RUN.FAILED)  # gave up: finished
        self._runs(3, RUN.PENDING, finished=False)
        self._runs(1, RUN.RUNNING, finished=False)
        self._runs(2, RUN.FAILED, finished=False)  # still retrying
        svc = WatchActionRunService(account_id=str(self.action.account_id))
        with CaptureQueriesContext(connection) as ctx:
            summary = svc.summary_for_action(str(self.action.id), since=timezone.now() - timedelta(days=7))
        self.assertEqual(len(ctx.captured_queries), 2)
        self.assertEqual(summary.evaluated, {RUN.SUCCEEDED: 2, RUN.GATED: 1, RUN.FAILED: 1})
        self.assertEqual((summary.pending, summary.running, summary.retrying), (3, 1, 2))

    def test_a_state_the_code_doesnt_know_is_logged_and_left_out(self) -> None:
        self._runs(1, RUN.SUCCEEDED)
        self._runs(1, "legacy")  # finished
        self._runs(1, "legacy", finished=False)  # in the queue
        with self.assertLogs("watches", "ERROR") as logs:
            first = self._page()
            summary = self.client.get(f"/v1/watches/{self.watch_id}/summary")
        self.assertTrue(any("unknown state" in line for line in logs.output), logs.output)
        self.assertEqual(first["summary"]["evaluated"], {RUN.SUCCEEDED: 1})
        self.assertEqual(summary.status_code, 200, summary.content)
        (counts,) = summary.json()["steps"]
        self.assertEqual((counts["finished"], counts["unfinished"]), ({RUN.SUCCEEDED: 1}, {}))

    def test_an_unfinished_state_with_no_backlog_bucket_is_logged(self) -> None:
        self._runs(2, RUN.PENDING, finished=False)
        self._runs(1, RUN.SUCCEEDED, finished=False)  # no bucket (stands in for a state the contract gains)
        svc = WatchActionRunService(account_id=str(self.action.account_id))
        with self.assertLogs("watches", "ERROR") as logs:
            summary = svc.summary_for_action(str(self.action.id), since=timezone.now() - timedelta(days=7))
        self.assertTrue(any("no backlog bucket" in line and "succeeded" in line for line in logs.output), logs.output)
        self.assertEqual((summary.pending, summary.running, summary.retrying), (2, 0, 0))

    def test_unfinished_states_with_no_backlog_bucket_are_logged_in_one_line(self) -> None:
        self._runs(2, RUN.PENDING, finished=False)
        self._runs(1, RUN.SUCCEEDED, finished=False)  # no bucket (stands in for states the contract gains)
        self._runs(1, RUN.GATED, finished=False)
        svc = WatchActionRunService(account_id=str(self.action.account_id))
        with self.assertLogs("watches", "ERROR") as logs:
            summary = svc.summary_for_action(str(self.action.id), since=timezone.now() - timedelta(days=7))
        (line,) = logs.output  # one line for every such state
        self.assertIn("'succeeded': 1", line)
        self.assertIn("'gated': 1", line)
        self.assertEqual((summary.pending, summary.running, summary.retrying), (2, 0, 0))
