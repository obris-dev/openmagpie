"""Moving a step (`POST /v1/actions/<id>/move`): the chain renumbered, each
step's id and settings kept, and the one order rule every chain change keeps:
a step takes values only from steps above it."""

from typing import Any

from django.test import TestCase
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from common.locks import path_chain_lock
from watches.models import Watch, WatchAction
from watches.services import WatchActionService
from watches.tests_step_input_checks import _extract, _webhook

FIX = ": move this step below it, or send another field"


def _log() -> dict[str, Any]:
    return {"kind": "log", "config": {}}


class StepMoveTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="stepmove@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        # Extract (company), a log, a webhook sending the Extract's company.
        made = self.client.post(
            "/v1/watches", {"name": "w", "feed_ids": [], "actions": [_extract("company"), _log()]}, format="json"
        )
        self.assertEqual(made.status_code, 201, made.content)
        self.watch_id = made.json()["id"]
        self.extract_id, self.log_id = (step["id"] for step in made.json()["actions"])
        hook = self._add(_webhook({"who": {"step": self.extract_id, "field": "company"}}))
        self.assertEqual(hook.status_code, 201, hook.content)
        self.webhook_id = hook.json()["action"]["id"]

    def _add(self, step: dict[str, Any], rank: int | None = None):
        body = step if rank is None else {**step, "rank": rank}
        return self.client.post(f"/v1/watches/{self.watch_id}/actions", body, format="json")

    def _move(self, step_id: str, rank: Any, *, dry_run: bool = False, **body: Any):
        query = "?dry_run=true" if dry_run else ""
        return self.client.post(f"/v1/actions/{step_id}/move{query}", {"rank": rank, **body}, format="json")

    def _order(self) -> list[str]:
        path_id = Watch.objects.get(id=self.watch_id).initial_path_id
        return list(WatchAction.objects.filter(path_id=path_id).order_by("rank").values_list("id", flat=True))

    def test_moves_a_step_up_and_down_keeping_every_step_as_it_was(self) -> None:
        configs = {str(row.id): row.config for row in WatchAction.objects.all()}
        up = self._move(self.log_id, 2)
        self.assertEqual(up.status_code, 200, up.content)
        self.assertEqual((up.json()["action"]["id"], up.json()["action"]["rank"]), (self.log_id, 2))
        self.assertEqual([str(i) for i in self._order()], [self.extract_id, self.webhook_id, self.log_id])
        down = self._move(self.log_id, 1)
        self.assertEqual(down.status_code, 200, down.content)
        self.assertEqual([str(i) for i in self._order()], [self.extract_id, self.log_id, self.webhook_id])
        self.assertEqual({str(row.id): row.config for row in WatchAction.objects.all()}, configs)

    def test_a_move_to_its_own_place_changes_nothing(self) -> None:
        resp = self._move(self.log_id, 1)
        self.assertEqual((resp.status_code, resp.json()["action"]["rank"]), (200, 1), resp.content)
        self.assertEqual([str(i) for i in self._order()], [self.extract_id, self.log_id, self.webhook_id])

    def test_a_rank_past_the_last_step_or_not_a_place_is_refused_under_rank(self) -> None:
        past = self._move(self.log_id, 3)
        self.assertEqual((past.status_code, past.json()), (400, {"rank": ["this watch's steps go up to rank 2"]}))
        for bad in (-1, "x", None):
            refused = self._move(self.log_id, bad)
            self.assertEqual((refused.status_code, list(refused.json())), (400, ["rank"]), bad)

    def test_a_step_cant_move_above_a_step_whose_values_it_takes(self) -> None:
        resp = self._move(self.webhook_id, 0)
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(
            resp.json(),
            {
                "error": "step_out_of_order",
                "steps": [{"id": self.extract_id, "rank": 0, "kind": "extract"}],
                # The first place: nothing can go above it, so no "move it up first".
                "detail": (
                    "Step 3 (webhook) takes 'company' from Step 1 (extract), which has to run before it: "
                    "change what Step 3 (webhook) sends"
                ),
            },
        )
        self.assertEqual([str(i) for i in self._order()], [self.extract_id, self.log_id, self.webhook_id])
        # Below the first place, the step it takes from can go up first.
        self._move(self.extract_id, 1)
        resp = self._move(self.webhook_id, 1)
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(
            resp.json()["detail"],
            "Step 3 (webhook) takes 'company' from Step 2 (extract), which has to run before it: "
            "move Step 2 (extract) up first, or change what Step 3 (webhook) sends",
        )

    def test_a_step_cant_move_below_a_step_that_takes_its_values(self) -> None:
        resp = self._move(self.extract_id, 2)
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json()["steps"], [{"id": self.webhook_id, "rank": 2, "kind": "webhook"}])
        self.assertEqual(
            resp.json()["detail"],
            "Step 3 (webhook) takes values from Step 1 (extract), which has to run before it: change what it sends first",
        )
        # Past the log alone it's fine: the webhook still runs after it.
        self.assertEqual(self._move(self.extract_id, 1).status_code, 200)

    def test_several_steps_taking_its_values_are_named_together(self) -> None:
        second = self._add(_webhook({"who": {"step": self.extract_id, "field": "company"}}))
        self.assertEqual(second.status_code, 201, second.content)
        resp = self._move(self.extract_id, 3)
        self.assertEqual(
            resp.json()["detail"],
            "Step 3 (webhook), Step 4 (webhook) take values from Step 1 (extract), which has to run before them: "
            "change what they send first",
        )

    def test_a_run_finishing_after_a_move_goes_on_along_the_chain_as_it_stands(self) -> None:
        # The drain reads a run's step before a slow judge; the step moves meanwhile.
        read_before = WatchAction.objects.get(id=self.log_id)  # rank 1, the webhook after it
        self.assertEqual(self._move(self.log_id, 2).status_code, 200)
        actions = WatchActionService(account_id=str(read_before.account_id))
        self.assertIsNone(actions.next_in_chain(read_before))  # last now: its posts end here
        # Gone meanwhile: the place it had.
        WatchAction.objects.filter(id=self.log_id).delete()
        self.assertIsNone(actions.next_in_chain(read_before))

    def test_a_move_from_a_place_the_step_has_left_is_a_409(self) -> None:
        # The client saw the log at rank 1; another change moved it to 2 first.
        self.assertEqual(self._move(self.log_id, 2, from_rank=1).status_code, 200)
        stale = self._move(self.log_id, 0, from_rank=1)
        self.assertEqual(stale.status_code, 409, stale.content)
        self.assertEqual(
            stale.json(), {"detail": "this watch's steps changed since they were read; read them again and retry"}
        )
        self.assertEqual([str(i) for i in self._order()], [self.extract_id, self.webhook_id, self.log_id])
        # Left out, the place isn't checked (as older clients send it).
        self.assertEqual(self._move(self.log_id, 1).status_code, 200)

    def test_a_dry_run_says_where_it_would_go_and_saves_nothing(self) -> None:
        preview = self._move(self.log_id, 2, dry_run=True)
        self.assertEqual(preview.status_code, 200, preview.content)
        self.assertEqual((preview.json()["dry_run"], preview.json()["action"]["rank"]), (True, 2))
        self.assertEqual([str(i) for i in self._order()], [self.extract_id, self.log_id, self.webhook_id])
        refused = self._move(self.webhook_id, 0, dry_run=True)
        self.assertEqual((refused.status_code, refused.json()["error"]), (400, "step_out_of_order"))

    def test_another_chain_change_in_progress_is_a_409(self) -> None:
        with path_chain_lock(str(Watch.objects.get(id=self.watch_id).initial_path_id)) as held:
            self.assertTrue(held)
            resp = self._move(self.log_id, 2)
        self.assertEqual(resp.status_code, 409, resp.content)
        self.assertEqual([str(i) for i in self._order()], [self.extract_id, self.log_id, self.webhook_id])

    def test_another_accounts_step_is_a_404(self) -> None:
        other = SignupOperation(email="stepmove-other@example.com", password="Str0ng-Passw0rd!").run()
        client = APIClient()
        client.force_authenticate(user=other)
        resp = client.post(f"/v1/actions/{self.log_id}/move", {"rank": 2}, format="json")
        self.assertEqual(resp.status_code, 404, resp.content)

    def test_a_whole_watch_save_keeps_the_same_rule(self) -> None:
        ref = {"who": {"step": self.extract_id, "field": "company"}}
        extract = {**_extract("company"), "id": self.extract_id}
        body = {"name": "w", "feed_ids": [], "actions": [_webhook(ref), extract]}
        resp = self.client.put(f"/v1/watches/{self.watch_id}", body, format="json")
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(
            resp.json()["actions"]["0"]["config"],
            {"fields.who": [f"Step 2 (extract) runs after this step, so its 'company' isn't there yet{FIX}"]},
        )
        # The other way round is fine.
        body["actions"] = [extract, _webhook(ref)]
        self.assertEqual(self.client.put(f"/v1/watches/{self.watch_id}", body, format="json").status_code, 200)

    def test_an_add_or_an_edit_keeps_the_same_rule(self) -> None:
        ref = {"who": {"step": self.extract_id, "field": "company"}}
        added = self._add(_webhook(ref), rank=0)
        self.assertEqual(added.status_code, 400, added.content)
        self.assertEqual(
            added.json(),
            # Named as the person sees it now: the Extract is Step 1 until the new step goes in above it.
            {
                "config": {
                    "fields.who": [f"Step 1 (extract) runs after this step, so its 'company' isn't there yet{FIX}"]
                }
            },
        )
        # A webhook at the top taking nothing is fine; an edit naming the extract from there isn't.
        top = self._add(_webhook(), rank=0)
        self.assertEqual(top.status_code, 201, top.content)
        edited = self.client.put(f"/v1/actions/{top.json()['action']['id']}", _webhook(ref), format="json")
        self.assertEqual(edited.status_code, 400, edited.content)
        self.assertIn("runs after this step", edited.json()["config"]["fields.who"][0])

    def test_a_step_of_a_kind_this_server_doesnt_know_isnt_moved(self) -> None:
        WatchAction.objects.filter(id=self.log_id).update(kind="removed_plugin")
        resp = self._move(self.log_id, 2)
        self.assertEqual(resp.status_code, 404, resp.content)
        self.assertEqual([str(i) for i in self._order()], [self.extract_id, self.log_id, self.webhook_id])

    def test_an_edit_waits_its_turn_with_the_other_chain_changes(self) -> None:
        # An edit judges the chain's order, so it takes the chain lock as a move does.
        with path_chain_lock(str(Watch.objects.get(id=self.watch_id).initial_path_id)) as held:
            self.assertTrue(held)
            resp = self.client.put(f"/v1/actions/{self.log_id}", _log(), format="json")
        self.assertEqual(resp.status_code, 409, resp.content)
