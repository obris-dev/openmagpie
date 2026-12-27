"""Activity across an account's watches, its lists: `GET /v1/activity?stage=`
lists what happened to items, each a fact about one run. The summary, and the
indexes' conditions, are tests_account_activity_summary; both share `_Watches`."""

from __future__ import annotations

from datetime import timedelta

import ulid
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from common.keyset import encode_cursor
from openmagpie_schema.watch_enums import (
    TERMINAL_STATES,
    ActivityList,
    WatchActionKind,
    WatchActionRunState,
    choices,
)
from watches.models import WatchAction, WatchActionRun
from watches.services.runs import page_time

RUN = WatchActionRunState
HOUR = timedelta(hours=1)
KIND = WatchActionKind
FILTER = {"kind": KIND.SEMANTIC_FILTER.value, "config": {"instructions": "a team hiring", "threshold": 0.8}}
WEBHOOK = {"kind": KIND.WEBHOOK.value, "config": {"url": "https://hook.example.com/x"}}
LOG = {"kind": KIND.LOG.value, "config": {"prefix": "[p]"}}
FILTER_B = {"kind": KIND.SEMANTIC_FILTER.value, "config": {"instructions": "a senior role", "threshold": 0.8}}
WEBHOOK_B = {"kind": KIND.WEBHOOK.value, "config": {"url": "https://other.example.com/y"}}


class _Watches(TestCase):
    """An account with a watch that filters then sends to a webhook
    ("Hiring"), one that only logs ("Logs"), and one that filters twice, sends
    to two webhooks and then logs ("Fanout"); runs are made directly."""

    def setUp(self) -> None:
        self.user = SignupOperation(email="activity@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.watch_of: dict[str, str] = {}
        self.hiring, (self.filter, self.webhook) = self._watch("Hiring", [FILTER, WEBHOOK])
        self.logs, (self.log,) = self._watch("Logs", [LOG])
        self.fanout, self.fanout_steps = self._watch("Fanout", [FILTER, FILTER_B, WEBHOOK, WEBHOOK_B, LOG])

    def _watch(self, name: str, steps: list[dict]) -> tuple[str, list[WatchAction]]:
        resp = self.client.post("/v1/watches", {"name": name, "feed_ids": [], "actions": steps}, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        body = resp.json()
        actions = [WatchAction.objects.get(id=step["id"]) for step in body["actions"]]
        self.watch_of.update({str(step.id): body["id"] for step in actions})
        return body["id"], actions

    def _run(
        self,
        step: WatchAction,
        state: RUN,
        *,
        ago: timedelta | None = HOUR,
        item: str | None = None,
        attempts: int = 1,
        kind: str | None = None,
    ) -> WatchActionRun:
        """A run of `step` for `item` (a new post by default), created and
        finished `ago` (None: created now, not finished). A first step's run is
        where its post entered the watch (no prior run); a later step's has a
        prior run (a stand-in id), as the drain gives it."""
        first = not WatchAction.objects.filter(path_id=step.path_id, rank__lt=step.rank).exists()
        now = timezone.now()
        run = WatchActionRun.objects.create(
            account_id=step.account_id,
            watch_id=self.watch_of[str(step.id)],
            action_id=str(step.id),
            kind=kind or step.kind,
            feed_item_id=item or ulid.ulid(),
            state=state,
            attempts=attempts,
            scheduled_at=now,
            completed_at=None if ago is None else now - ago,
            prior_run_id="" if first else ulid.ulid(),
        )
        if ago is not None:
            WatchActionRun.objects.filter(id=run.id).update(created_at=now - ago)
            run.refresh_from_db()
        return run

    def _through(self, *, delivered: bool = True) -> str:
        """A post the filter passed and the webhook then delivered (or is
        still sending): its id."""
        item = ulid.ulid()
        self._run(self.filter, RUN.SUCCEEDED, ago=2 * HOUR, item=item)
        self._run(self.webhook, RUN.SUCCEEDED if delivered else RUN.PENDING, ago=HOUR if delivered else None, item=item)
        return item

    def _list(self, query: str) -> dict:
        resp = self.client.get(f"/v1/activity?{query}")
        self.assertEqual(resp.status_code, 200, resp.content)
        return resp.json()

    def _statuses(self, query: str) -> list[tuple[str, str]]:
        """Each row's status and the step its deciding run is of."""
        return [(row["status"], row["run"]["action_id"]) for row in self._list(query)["items"]]


class ActivityListTests(_Watches):
    def test_delivered_is_a_succeeded_delivery_run(self) -> None:
        self._through()
        self._through(delivered=False)  # still sending: waiting, not delivered
        logged = self._run(self.log, RUN.SUCCEEDED)  # writing the log delivers too
        self.assertEqual(
            sorted(self._statuses("stage=delivered")),
            sorted([("delivered", str(self.webhook.id)), ("delivered", str(logged.action_id))]),
        )

    def test_filtered_out_and_failed_are_the_run_that_stopped_the_post(self) -> None:
        self._run(self.filter, RUN.GATED)
        gave_up = self._run(self.webhook, RUN.FAILED, attempts=3)
        errored = self._run(self.log, RUN.ERRORED)
        self._run(self.webhook, RUN.FAILED, ago=None)  # still retrying: waiting
        self.assertEqual(self._statuses("stage=filtered_out"), [("filtered_out", str(self.filter.id))])
        failed = {row["run"]["id"] for row in self._list("stage=failed")["items"]}
        self.assertEqual(failed, {str(gave_up.id), str(errored.id)})

    def test_waiting_is_the_queue_whatever_the_range(self) -> None:
        self._run(self.webhook, RUN.PENDING, ago=None)
        self._run(self.webhook, RUN.FAILED, ago=None)
        self._run(self.log, RUN.RUNNING, ago=None)
        self._run(self.log, RUN.SUCCEEDED)
        rows = self._list("stage=waiting&window=24h")["items"]
        self.assertEqual({row["status"] for row in rows}, {"waiting"})
        self.assertEqual(len(rows), 3)

    def test_entered_rows_are_what_each_posts_first_step_did(self) -> None:
        delivered = self._through()
        sending = self._through(delivered=False)
        stopped = self._run(self.filter, RUN.GATED).feed_item_id
        logged = self._run(self.log, RUN.SUCCEEDED).feed_item_id  # a log first: it delivered the post
        arriving = self._run(self.filter, RUN.PENDING, ago=None).feed_item_id  # entered, still waiting
        self._run(self.webhook, RUN.FAILED, attempts=3)  # a later step's run: not where a post entered
        rows = self._list("stage=entered")["items"]
        first = {row["run"]["feed_item_id"]: (row["status"], row["run"]["action_id"]) for row in rows}
        passed = ("passed", str(self.filter.id))
        self.assertEqual(
            first,
            {
                delivered: passed,
                sending: passed,
                stopped: ("filtered_out", str(self.filter.id)),
                logged: ("delivered", str(self.log.id)),
                arriving: ("waiting", str(self.filter.id)),
            },
        )

    def test_a_first_step_in_any_finished_state_lists_as_entered(self) -> None:
        # The entered list holds a first step's run whatever became of it.
        for state in sorted(TERMINAL_STATES):
            self._run(self.filter, state)
        statuses = sorted(row["status"] for row in self._list("stage=entered")["items"])
        self.assertEqual(statuses, ["failed", "filtered_out", "passed", "skipped"])

    def test_each_list_names_its_page_time_and_an_unknown_one_raises(self) -> None:
        run = self._run(self.filter, RUN.GATED)
        self.assertEqual(page_time(ActivityList.ENTERED, run), run.created_at)
        self.assertEqual(page_time(ActivityList.FILTERED_OUT, run), run.completed_at)
        for listed in (ActivityList.WAITING, "judged"):
            with self.subTest(listed=listed), self.assertRaises(ValueError):
                page_time(listed, run)  # ty: ignore[invalid-argument-type]

    def test_a_post_enters_once_however_many_steps_it_runs(self) -> None:
        first, second, *_ = self.fanout_steps
        item = ulid.ulid()
        self._run(first, RUN.SUCCEEDED, ago=3 * HOUR, item=item)
        self._run(second, RUN.GATED, ago=2 * HOUR, item=item)
        rows = self._list(f"stage=entered&watch={self.fanout}")["items"]
        self.assertEqual([(row["run"]["action_id"], row["status"]) for row in rows], [(str(first.id), "passed")])

    def test_entered_pages_and_keeps_to_the_range_by_when_the_post_came_in(self) -> None:
        # Came in 10 days ago, finished an hour ago: entered then, not now.
        late = self._run(self.filter, RUN.GATED, ago=10 * 24 * HOUR)
        WatchActionRun.objects.filter(id=late.id).update(completed_at=timezone.now() - HOUR)
        self.assertEqual(self._list("stage=entered")["items"], [])
        oldest, middle, newest = (self._run(self.filter, RUN.GATED, ago=n * HOUR) for n in (3, 2, 1))
        page = self._list("stage=entered&limit=2")
        self.assertEqual([row["run"]["id"] for row in page["items"]], [str(newest.id), str(middle.id)])
        rest = self._list(f"stage=entered&limit=2&after={page['next_cursor']}")
        self.assertEqual([row["run"]["id"] for row in rest["items"]], [str(oldest.id)])
        self.assertIsNone(rest["next_cursor"])

    def test_failed_pages_across_step_kinds_in_time_order(self) -> None:
        oldest = self._run(self.webhook, RUN.FAILED, ago=3 * HOUR, attempts=3)
        middle = self._run(self.log, RUN.ERRORED, ago=2 * HOUR)
        newest = self._run(self.webhook, RUN.ERRORED, ago=HOUR)
        page = self._list("stage=failed&limit=2")
        self.assertEqual([row["run"]["id"] for row in page["items"]], [str(newest.id), str(middle.id)])
        rest = self._list(f"stage=failed&limit=2&after={page['next_cursor']}")
        self.assertEqual([row["run"]["id"] for row in rest["items"]], [str(oldest.id)])
        self.assertIsNone(rest["next_cursor"])

    def test_a_finished_stage_keeps_to_the_range(self) -> None:
        self._run(self.filter, RUN.GATED, ago=10 * 24 * HOUR)
        self.assertEqual(self._list("stage=filtered_out")["items"], [])
        self.assertEqual(len(self._list("stage=filtered_out&window=30d")["items"]), 1)

    def test_pages_newest_first_and_ends_without_a_cursor(self) -> None:
        first_done = self._run(self.filter, RUN.GATED, ago=3 * HOUR)
        self._run(self.filter, RUN.GATED, ago=2 * HOUR)
        self._run(self.filter, RUN.GATED, ago=HOUR)
        page = self._list("stage=filtered_out&limit=2")
        self.assertEqual(len(page["items"]), 2)
        rest = self._list(f"stage=filtered_out&limit=2&after={page['next_cursor']}")
        self.assertEqual([row["run"]["id"] for row in rest["items"]], [str(first_done.id)])
        self.assertIsNone(rest["next_cursor"])
        self._run(self.filter, RUN.GATED, ago=4 * HOUR)  # now an exact multiple of the page
        last = self._list(f"stage=filtered_out&limit=2&after={page['next_cursor']}")
        self.assertEqual(len(last["items"]), 2)
        self.assertIsNone(last["next_cursor"])

    def test_the_side_tables_name_the_watch_and_the_step(self) -> None:
        self._through()
        page = self._list("stage=delivered")
        self.assertEqual(page["watches"][self.hiring]["name"], "Hiring")
        self.assertEqual(page["actions"][str(self.webhook.id)]["kind"], KIND.WEBHOOK.value)
        self.assertEqual(page["actions"][str(self.webhook.id)]["rank"], 1)
        # Display fields only: a step's settings are its own read.
        self.assertEqual(set(page["actions"][str(self.webhook.id)]), {"id", "kind", "rank", "resource_name"})

    def test_watch_narrows_and_another_accounts_watch_is_a_404(self) -> None:
        self._run(self.filter, RUN.GATED)
        self._run(self.log, RUN.ERRORED)
        self.assertEqual(len(self._list(f"stage=failed&watch={self.hiring}")["items"]), 0)
        self.assertEqual(len(self._list(f"stage=failed&watch={self.logs}")["items"]), 1)
        other = SignupOperation(email="other@example.com", password="Str0ng-Passw0rd!").run()
        client = APIClient()
        client.force_authenticate(user=other)
        resp = client.get(f"/v1/activity?stage=failed&watch={self.logs}")
        self.assertEqual(resp.status_code, 404)

    def test_waiting_pages_by_run_id(self) -> None:
        queued = sorted((str(self._run(self.webhook, RUN.PENDING, ago=None).id) for _ in range(3)), reverse=True)
        page = self._list("stage=waiting&limit=2")
        self.assertEqual([row["run"]["id"] for row in page["items"]], queued[:2])
        self.assertEqual(page["next_cursor"], queued[1])
        rest = self._list(f"stage=waiting&limit=2&after={page['next_cursor']}")
        self.assertEqual([row["run"]["id"] for row in rest["items"]], queued[2:])
        self.assertIsNone(rest["next_cursor"])
        # A finished list's (time, id) cursor isn't a waiting cursor.
        resp = self.client.get(f"/v1/activity?stage=waiting&after={encode_cursor(timezone.now(), queued[0])}")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("after", resp.json())

    def test_a_watch_or_cursor_that_isnt_an_id_never_reaches_a_query(self) -> None:
        for url in ("/v1/activity?stage=failed&watch=%00", "/v1/activity/summary?watch=%00"):
            with self.subTest(url=url):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 404)
                self.assertEqual(resp.json()["error"], "not_found")
        bad = encode_cursor(timezone.now(), "\x00")
        resp = self.client.get(f"/v1/activity?stage=failed&after={bad}")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["error"], "invalid_cursor")

    def test_a_stage_it_cant_list_is_a_400_under_stage(self) -> None:
        for query, problem in (("", "stage is required"), ("stage=passed", "unknown stage 'passed'")):
            with self.subTest(query=query):
                resp = self.client.get(f"/v1/activity?{query}")
                self.assertEqual(resp.status_code, 400)
                self.assertEqual(resp.json(), {"stage": [f"{problem}; known: {choices(ActivityList)}"]})

    def test_runs_finished_at_the_same_moment_page_without_loss_or_repeat(self) -> None:
        # A digest batch completes its runs at one time: ties, in one slice
        # and across slices, page by id.
        runs = [
            self._run(self.webhook, RUN.FAILED, attempts=3),
            self._run(self.webhook, RUN.ERRORED),
            self._run(self.log, RUN.ERRORED),
        ]
        WatchActionRun.objects.filter(id__in=[run.id for run in runs]).update(completed_at=timezone.now() - HOUR)
        seen: list[str] = []
        after = ""
        for _ in range(len(runs) + 1):
            page = self._list("stage=failed&limit=1" + (f"&after={after}" if after else ""))
            seen += [row["run"]["id"] for row in page["items"]]
            if (after := page["next_cursor"]) is None:
                break
        self.assertEqual(seen, sorted((str(run.id) for run in runs), reverse=True))

    def test_a_page_reads_the_same_number_of_queries_whatever_its_size(self) -> None:
        def queries(n: int) -> int:
            WatchActionRun.objects.all().delete()
            for _ in range(n):
                self._through()
            with CaptureQueriesContext(connection) as ctx:
                self._list("stage=entered")
            return len(ctx.captured_queries)

        self.assertEqual(queries(2), queries(6))
