"""Every list paged by id, across the apps, refuses a cursor that isn't
one (`common.api_params.parse_after`): read here, above the apps it calls."""

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.services import AccountService
from auth_api.operations.signup import SignupOperation
from integrations.testing import stored_signal


class ListCursorTests(TestCase):
    """Every list paged by id refuses a cursor that isn't one, as a 400
    under `after`, never a 500 from the query."""

    def test_each_list_refuses_a_cursor_that_isnt_an_id(self) -> None:
        user = SignupOperation(email="cursor@example.com", password="Str0ng-Passw0rd!").run()
        client = APIClient()
        client.force_authenticate(user=user)
        feed = {"name": "F", "kind": "curated", "poll_interval_seconds": 300, "data": {}, "sources": []}
        feed_id = client.post("/v1/feeds", feed, format="json").json()["id"]
        webhook_id = client.post(
            "/v1/webhooks", {"name": "W", "url": "https://hooks.example.com/in"}, format="json"
        ).json()["id"]
        account_id = str(AccountService.Global.primary_account_id_for(user_id=str(user.id)))
        signal_id = stored_signal(
            account_id=account_id, name="S", url="https://bower.example.com/v1/signals/a/ingest/t"
        ).id
        step = {"kind": "log", "config": {"delivery": "instant"}}
        made = client.post("/v1/watches", {"name": "W", "feed_ids": [], "actions": [step]}, format="json")
        action_id = made.json()["actions"][0]["id"]
        for route in (
            "/v1/watches",
            "/v1/feeds",
            f"/v1/feeds/{feed_id}/watches",
            f"/v1/feeds/{feed_id}/sources",
            "/v1/webhooks",
            f"/v1/webhooks/{webhook_id}/watches",
            f"/v1/webhooks/{webhook_id}/used-by",
            f"/v1/openbower/signals/{signal_id}/watches",
            f"/v1/openbower/signals/{signal_id}/used-by",
            "/v1/action-backfills",
            f"/v1/actions/{action_id}/activity",
            f"/v1/actions/{action_id}/deliveries",
        ):
            with self.subTest(route=route):
                refused = client.get(route, {"after": "a\x00b"})
                self.assertEqual((refused.status_code, list(refused.json())), (400, ["after"]), refused.content)
