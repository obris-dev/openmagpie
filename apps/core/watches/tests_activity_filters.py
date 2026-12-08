"""An action's run list (`GET /v1/actions/<id>/activity`) narrowed the way a
step page's outcome tabs narrow it: `?state=` as a comma list and
`?finished=true|false`, with the `completed_*` window. Each tab lists exactly
the runs its count counts."""

from datetime import timedelta
from urllib.parse import urlencode

from django.utils import timezone

from openmagpie_schema.watch_enums import WatchActionRunState
from watches.services.runs import WatchActionRunService
from watches.tests_activity_paging import _ActionWithRuns

RUN = WatchActionRunState
HOUR = timedelta(hours=1)


class ActionRunsFilterTests(_ActionWithRuns):
    """The run list's state and finished filters."""

    def _get(self, query: str):
        return self.client.get(f"/v1/actions/{self.action.id}/activity?{query}")

    def _ids(self, query: str) -> set[str]:
        resp = self._get(query)
        self.assertEqual(resp.status_code, 200, resp.content)
        return {item["id"] for item in resp.json()["items"]}

    def _week(self) -> None:
        """A step's week: every outcome, one run finished too long ago, and the queue."""
        self.passed = self._run(RUN.SUCCEEDED, completed_ago=HOUR)
        self.gated = self._run(RUN.GATED, completed_ago=HOUR)
        self.gave_up = self._run(RUN.FAILED, completed_ago=HOUR)
        self.errored = self._run(RUN.ERRORED, completed_ago=HOUR)
        self.old = self._run(RUN.SUCCEEDED, completed_ago=timedelta(days=8))
        self.pending = self._run(RUN.PENDING, completed_ago=None)
        self.running = self._run(RUN.RUNNING, completed_ago=None)
        self.retrying = self._run(RUN.FAILED, completed_ago=None)

    def test_state_takes_a_comma_list_and_one_value_as_before(self) -> None:
        self._week()
        self.assertEqual(self._ids("state=succeeded"), {self.passed, self.old})
        self.assertEqual(self._ids("state=failed,errored"), {self.gave_up, self.errored, self.retrying})

    def test_an_unknown_state_in_the_list_is_a_400_naming_it(self) -> None:
        resp = self._get("state=failed,nope")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertIn("nope", resp.json()["state"][0])

    def test_finished_splits_a_retrying_failure_from_one_that_gave_up(self) -> None:
        self._week()
        self.assertEqual(self._ids("state=failed&finished=true"), {self.gave_up})
        self.assertEqual(self._ids("state=failed&finished=false"), {self.retrying})
        self.assertEqual(self._ids("finished=false"), {self.pending, self.running, self.retrying})
        bad = self._get("finished=maybe")
        self.assertEqual(bad.status_code, 400, bad.content)
        self.assertIn("finished", bad.json())

    def test_a_window_lists_only_finished_runs(self) -> None:
        self._week()
        in_range = {self.passed, self.gated, self.gave_up, self.errored}
        self.assertEqual(self._ids("completed_since=7d"), in_range)  # All: the queue is Waiting's

    def test_each_tab_lists_exactly_what_its_count_counts(self) -> None:
        self._week()
        since = timezone.now() - timedelta(days=7)
        counts = WatchActionRunService(account_id=str(self.action.account_id)).counts_for_actions(
            [str(self.action.id)], since=since
        )[str(self.action.id)]
        window = f"completed_since={since.isoformat().replace('+00:00', 'Z')}"
        tabs = {
            "passed": (f"state=succeeded&{window}", counts.finished.get(RUN.SUCCEEDED, 0)),
            "filtered out": (f"state=gated&{window}", counts.finished.get(RUN.GATED, 0)),
            "failed": (
                f"state=failed,errored&{window}",
                counts.finished.get(RUN.FAILED, 0) + counts.finished.get(RUN.ERRORED, 0),
            ),
            "waiting": ("state=pending,running,failed&finished=false", sum(counts.unfinished.values())),
            "all": (window, sum(counts.finished.values())),
        }
        for tab, (query, count) in tabs.items():
            with self.subTest(tab=tab):
                self.assertEqual(len(self._ids(query)), count)

    def test_an_ended_range_bounds_a_tab_like_its_count(self) -> None:
        now = timezone.now()
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        yesterday = self._run(RUN.SUCCEEDED, completed_ago=now - (midnight - 2 * HOUR))
        self._run(RUN.SUCCEEDED, completed_ago=timedelta(minutes=1))  # today: outside yesterday
        summary = self.client.get(f"/v1/watches/{self.watch_id}/summary?window=yesterday").json()
        (counts,) = summary["steps"]
        window = urlencode({"completed_since": summary["since"], "completed_until": summary["until"]})
        self.assertEqual(self._ids(f"state=succeeded&{window}"), {yesterday})
        self.assertEqual(counts["finished"], {"succeeded": 1})

    def test_paging_keeps_the_filter(self) -> None:
        self._week()
        first = self._get("state=failed,errored&finished=true&limit=1").json()
        rest = self._get(f"state=failed,errored&finished=true&limit=1&after={first['next_cursor']}").json()
        self.assertEqual(
            {item["id"] for item in first["items"] + rest["items"]},
            {self.gave_up, self.errored},
        )
        self.assertIsNone(rest["next_cursor"])

    def test_a_tab_skips_the_summary_and_a_state_filter_keeps_it(self) -> None:
        self._week()
        self.assertIsNone(self._get("finished=false").json()["summary"])
        self.assertIsNone(self._get("completed_since=7d").json()["summary"])
        self.assertIsNotNone(self._get("state=succeeded").json()["summary"])  # the CLI's `activity list --state`
