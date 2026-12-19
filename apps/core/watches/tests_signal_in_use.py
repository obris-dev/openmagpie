"""A saved OpenBower signal a step sends to: its delete refused while any
live step does (its watches named, a step whose watch is gone never
counting), the same watches read for its Used by and listed for `watch list
--signal`. The machinery is the webhook's, by resource (`tests_webhook_in_use`
covers its paging and query bounds); these pin the signal's routes, words
and kind."""

from typing import Any

import ulid
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.models import OpenBowerSignal
from integrations.testing import stored_signal
from openmagpie_schema.watch_enums import ActionResourceKind
from watches.models import WatchAction

SIGNAL_URL = "https://bower.example.com/v1/signals/01SIG/ingest/T0K3N"
OWN_URL = "https://own.example.com/v1/signals/01OWN/ingest/tok"


class SignalInUseTests(TestCase):
    def setUp(self) -> None:
        user = SignupOperation(email="signal-inuse@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        self.account_id = str(AccountService.Global.primary_account_id_for(user_id=str(user.id)))
        self.signal_id = str(stored_signal(account_id=self.account_id, name="Hiring leads", url=SIGNAL_URL).id)
        self.route = f"/v1/openbower/signals/{self.signal_id}"

    def _watch(self, name: str, *configs: dict[str, Any]) -> dict[str, Any]:
        steps = [
            {"kind": "bower", "config": {"delivery": "instant", "columns": {"c_title": "title"}, **c}} for c in configs
        ]
        made = self.client.post("/v1/watches", {"name": name, "feed_ids": [], "actions": steps}, format="json")
        self.assertEqual(made.status_code, 201, made.content)
        return made.json()

    def _used_by(self, **params: Any) -> dict[str, Any]:
        return self.client.get(f"{self.route}/used-by", params).json()

    def test_a_delete_is_refused_while_a_step_sends_to_it_and_names_its_watch(self) -> None:
        watch = self._watch("Hiring watch", {"url": OWN_URL}, {"signal_id": self.signal_id})
        refused = self.client.delete(self.route)
        self.assertEqual(refused.status_code, 409, refused.content)
        body = refused.json()
        self.assertEqual((body["error"], body["watch_count"]), ("openbower_signal_in_use", 1))
        self.assertEqual(body["watches"], [{"watch_id": watch["id"], "watch_name": "Hiring watch", "step_count": 1}])
        self.assertEqual(
            body["detail"],
            "Used in 1 watch (Hiring watch). Point the steps that send to it at another signal or a URL of their own first.",
        )
        self.assertTrue(OpenBowerSignal.objects.filter(id=self.signal_id).exists())
        # The same watches, read for its drawer's Used by.
        used = self._used_by()
        self.assertEqual((used["watch_count"], used["watches"]), (1, body["watches"]))

    def test_once_no_step_uses_it_the_delete_goes_through(self) -> None:
        watch = self._watch("Hiring watch", {"signal_id": self.signal_id})
        self.assertEqual(self.client.delete(f"/v1/watches/{watch['id']}").status_code, 204)
        self.assertEqual(self._used_by(), {"watch_count": 0, "watches": [], "next_cursor": None})
        self.assertEqual(self.client.delete(self.route).status_code, 204)
        self.assertFalse(OpenBowerSignal.objects.filter(id=self.signal_id).exists())

    def test_a_step_whose_watch_is_gone_never_blocks_the_delete(self) -> None:
        # Left behind without its watch (char pointers, no cascade): nothing to change.
        WatchAction.objects.create(
            account_id=self.account_id,
            path_id=str(ulid.ulid()),
            kind="bower",
            config={},
            rank=0,
            resource_kind=ActionResourceKind.OPENBOWER_SIGNAL,
            resource_id=self.signal_id,
        )
        self.assertEqual(self._used_by()["watch_count"], 0)
        self.assertEqual(self.client.delete(self.route).status_code, 204)

    def test_a_webhook_with_its_id_never_counts_for_it(self) -> None:
        # Ids are unique within a kind only: a webhook step holding the same
        # id is the webhook's, not the signal's, in the watches read and in
        # a watch's step count.
        own = self._watch("Own URL", {"url": OWN_URL})
        both = self._watch("Both", {"signal_id": self.signal_id})
        for watch in (own, both):
            WatchAction.objects.create(
                account_id=self.account_id,
                path_id=_path_of(watch),
                kind="webhook",
                config={},
                rank=1,
                resource_kind=ActionResourceKind.WEBHOOK,
                resource_id=self.signal_id,
            )
        used = self._used_by()
        self.assertEqual(used["watches"], [{"watch_id": both["id"], "watch_name": "Both", "step_count": 1}])
        listed = self.client.get(f"{self.route}/watches").json()["items"]
        self.assertEqual([watch["id"] for watch in listed], [both["id"]])

    def test_its_watches_list_every_one_that_sends_to_it_a_page_at_a_time(self) -> None:
        twice = self._watch("Twice", {"signal_id": self.signal_id}, {"signal_id": self.signal_id})
        self._watch("Own URL", {"url": OWN_URL})
        once = self._watch("Once", {"url": OWN_URL}, {"signal_id": self.signal_id})
        first = self.client.get(f"{self.route}/watches", {"limit": 1}).json()
        self.assertEqual([w["id"] for w in first["items"]], [once["id"]])
        last = self.client.get(f"{self.route}/watches", {"limit": 1, "after": first["next_cursor"]}).json()
        self.assertEqual(([w["id"] for w in last["items"]], last["next_cursor"]), ([twice["id"]], None))
        self.assertEqual(self._used_by()["watches"][1]["step_count"], 2)
        self.assertEqual(self.client.get(f"/v1/openbower/signals/{ulid.ulid()}/watches").status_code, 404)
        # Another account's signal is no one's here.
        theirs = stored_signal(account_id=str(ulid.ulid()), name="Theirs", url=SIGNAL_URL)
        self.assertEqual(self.client.get(f"/v1/openbower/signals/{theirs.id}/used-by").status_code, 404)


def _path_of(watch: dict[str, Any]) -> str:
    return str(WatchAction.objects.get(id=watch["actions"][0]["id"]).path_id)
