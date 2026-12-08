"""`GET /v1/action-activity/<id>`'s `journey`: the post's way through the
watch, every step of the chain in order with the same post's run there, in a
fixed number of queries."""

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
RESULTS = {
    "semantic_filter": {"passed": True, "score": 0.9, "reason": "matched", "enrichment_status": "disabled"},
    "log": {"rendered": "[s] Coach hired"},
}


class RunJourneyTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="runjourney@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def _watch(self, actions: list[dict]) -> tuple[str, list[str]]:
        resp = self.client.post("/v1/watches", {"name": "w", "feed_ids": [], "actions": actions}, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        body = resp.json()
        return body["id"], [action["id"] for action in body["actions"]]

    def _run(self, watch_id: str, action_id: str, item_id: str, *, account_id: str | None = None) -> WatchActionRun:
        kind = WatchAction.objects.get(id=action_id).kind
        return WatchActionRun.objects.create(
            account_id=account_id or Watch.objects.get(id=watch_id).account_id,
            watch_id=watch_id,
            action_id=action_id,
            kind=kind,
            feed_item_id=item_id,
            state="succeeded",
            scheduled_at=timezone.now(),
            completed_at=timezone.now(),
            result=RESULTS[kind],
        )

    def _journey(self, run: WatchActionRun) -> list[dict]:
        resp = self.client.get(f"/v1/action-activity/{run.id}")
        self.assertEqual(resp.status_code, 200, resp.content)
        return resp.json()["journey"]

    def test_every_step_in_order_with_the_posts_run_or_none(self) -> None:
        watch_id, (judge, second, log) = self._watch([FILTER, FILTER, LOG])
        item = ulid.ulid()
        first = self._run(watch_id, judge, item)
        last = self._run(watch_id, log, item)
        self._run(watch_id, judge, ulid.ulid())  # another post's run isn't read

        journey = self._journey(last)
        self.assertEqual([step["step_id"] for step in journey], [judge, second, log])
        self.assertEqual(journey[0]["run"]["id"], str(first.id))
        self.assertIsNone(journey[1]["run"])  # never reached this step
        self.assertEqual(journey[2]["run"]["id"], str(last.id))  # the opened run, in its place

    def test_another_accounts_run_of_the_same_post_is_not_read(self) -> None:
        watch_id, (judge, log) = self._watch([FILTER, LOG])
        item = ulid.ulid()
        mine = self._run(watch_id, judge, item)
        self._run(watch_id, log, item, account_id=ulid.ulid())
        self.assertIsNone(self._journey(mine)[1]["run"])

    def test_a_run_whose_watch_is_gone_has_no_journey(self) -> None:
        watch_id, (judge,) = self._watch([FILTER])
        run = self._run(watch_id, judge, ulid.ulid())
        WatchActionRun.objects.filter(id=run.id).update(watch_id=ulid.ulid())
        self.assertEqual(self._journey(run), [])

    def test_query_count_does_not_grow_with_the_chain(self) -> None:
        counts = []
        for chain in ([FILTER], [FILTER, LOG, LOG, LOG]):
            watch_id, steps = self._watch(chain)
            item = ulid.ulid()
            runs = [self._run(watch_id, step, item) for step in steps]
            with CaptureQueriesContext(connection) as queries:
                self.assertEqual(len(self._journey(runs[0])), len(chain))
            counts.append(len(queries))
        self.assertEqual(counts[0], counts[1], counts)
