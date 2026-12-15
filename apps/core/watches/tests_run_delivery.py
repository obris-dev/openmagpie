"""`GET /v1/action-activity/<id>`'s `delivery` and its `item`: a delivery run's
latest attempt, and this post's entry of what that attempt sent, found in the
stored body by the key the attempt recorded for the post (`entry_keys`). The
bodies are built by the real senders
(OpenBower's `build_push`, the webhook's `_build_payload`) from items keyed by
the real `delivery_key`, so a change to either side's shape fails here."""

import dataclasses
from collections.abc import Mapping
from typing import Any, ClassVar
from unittest import mock

import ulid
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.services import UserProfileService
from auth_api.operations.signup import SignupOperation
from feeds.models import Feed, FeedItem
from openmagpie_schema.watch import RUN_DELIVERED_ITEM_VALUE_LENGTH
from openmagpie_schema.watch_actions import BowerConfig, ValueRef, WatchActionConfigBase, WebhookConfig
from openmagpie_schema.watch_enums import DeliveryCadence
from watches import registry as config_registry
from watches.actions import registry as actions_registry
from watches.actions.bower import build_push
from watches.actions.protocol import ActionContext, ActionItem
from watches.actions.webhook import _build_payload
from watches.delivered_item import delivered_item_order, delivered_item_values
from watches.delivery_key import delivery_key
from watches.models import WatchAction, WatchActionDelivery, WatchActionRun
from watches.services.delivery_values import DeliveryValuesService


def _with_values(item: ActionItem, value_map: Mapping[str, ValueRef]) -> ActionItem:
    """`item` carrying `value_map`'s values, as a real send builds it."""
    values, missing = DeliveryValuesService.values_for_item(value_map, item.data)
    return dataclasses.replace(item, values=values, missing=missing)


class RunDeliveryTests(TestCase):
    def setUp(self) -> None:
        self.user = SignupOperation(email="rundelivery@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        profile = UserProfileService.Global.primary_for_user(user_id=str(self.user.id))
        assert profile is not None
        self.account_id = str(profile.account_id)
        self.feed = Feed.objects.create(account_id=self.account_id, user_id=ulid.ulid(), kind="rss", name="f")
        # The posts the last body was built for: feed item id -> key, which an
        # attempt records with its body (`entry_keys`), as the recorder does.
        self._keys: dict[str, str] = {}

    def _item(self, external_id: str, data: dict[str, Any] | None = None) -> FeedItem:
        return FeedItem.objects.create(
            account_id=self.account_id,
            feed_id=self.feed.id,
            source_kind="rss",
            external_id=external_id,
            occurred_at=timezone.now(),
            data=data or {"title": external_id},
        )

    def _sent(self, items: list[FeedItem]) -> list[ActionItem]:
        """The items as the senders get them, keyed by the real key."""
        self._keys = {str(it.id): delivery_key(it) for it in items}
        return [
            ActionItem(data=it.data, key=delivery_key(it), source_label=it.source_label, source_kind=it.source_kind)
            for it in items
        ]

    def _delivery(
        self,
        body: dict[str, Any],
        *,
        account_id: str | None = None,
        items: int = 1,
        keys: dict[str, str] | None = None,
    ) -> WatchActionDelivery:
        """An attempt carrying `body`, with the keys of the posts it was built
        for (the last body helper's, unless `keys` says otherwise)."""
        return WatchActionDelivery.objects.create(
            account_id=account_id or self.account_id,
            watch_id=ulid.ulid(),
            action_id=ulid.ulid(),
            delivery="instant",
            method="POST",
            target_host="hooks.example.com",
            state="succeeded",
            http_status=200,
            item_count=items,
            attempt=1,
            request_payload=body,
            entry_keys=self._keys if keys is None else keys,
        )

    def _webhook_body(self, items: list[FeedItem], include_fields: list[str] | None = None) -> dict:
        """The body the webhook sends for these items."""
        action = WatchAction(id=ulid.ulid(), kind="webhook")
        config = WebhookConfig(url="https://hooks.example.com/x", include_fields=include_fields or [])
        context = ActionContext(watch_id=ulid.ulid(), watch_name="w", delivery=DeliveryCadence.INSTANT)
        return _build_payload(action, config, self._sent(items), context).model_dump(mode="json")

    def _bower_body(self, items: list[FeedItem], columns: dict[str, str]) -> dict:
        """The push OpenBower is sent for these items."""
        config = BowerConfig(url="https://bower.example.com/x", columns=dict[str, ValueRef](columns))
        sent = [_with_values(item, config.value_map()) for item in self._sent(items)]
        return build_push(ulid.ulid(), config, sent).model_dump(mode="json")

    def _run(self, kind: str, item_id: str, delivery: WatchActionDelivery | None) -> WatchActionRun:
        return WatchActionRun.objects.create(
            account_id=self.account_id,
            watch_id=ulid.ulid(),
            action_id=ulid.ulid(),
            kind=kind,
            feed_item_id=item_id,
            state="succeeded",
            scheduled_at=timezone.now(),
            completed_at=timezone.now(),
            result={"http_status": 200},
            delivery_id=str(delivery.id) if delivery else "",
        )

    def _detail(self, run: WatchActionRun) -> dict:
        resp = self.client.get(f"/v1/action-activity/{run.id}")
        self.assertEqual(resp.status_code, 200, resp.content)
        return resp.json()

    def test_a_webhook_runs_delivery_and_its_item_as_sent(self) -> None:
        item = self._item("a1", {"title": "Coach hired", "points": 3})
        body = self._webhook_body([item])
        detail = self._detail(self._run("webhook", str(item.id), self._delivery(body)))
        self.assertEqual(detail["delivery"]["target_host"], "hooks.example.com")
        self.assertEqual(detail["delivery"]["http_status"], 200)
        self.assertEqual(
            detail["delivery"]["item"], {"title": "Coach hired", "points": "3"}
        )  # a non-text value as its JSON

    def test_an_openbower_run_reads_its_own_row_out_of_a_batch(self) -> None:
        batch = [self._item(f"b{n}", {"title": f"Post {n}"}) for n in range(1, 4)]
        body = self._bower_body(batch, {"c_title": "title"})
        detail = self._detail(self._run("bower", str(batch[1].id), self._delivery(body, items=3)))
        self.assertEqual(detail["delivery"]["item"], {"c_title": "Post 2"})
        self.assertEqual(detail["delivery"]["item_count"], 3)

    def test_a_long_value_is_cut(self) -> None:
        item = self._item("c1", {"body": "x" * (RUN_DELIVERED_ITEM_VALUE_LENGTH + 50)})
        body = self._webhook_body([item])
        sent = self._detail(self._run("webhook", str(item.id), self._delivery(body)))["delivery"]["item"]
        self.assertEqual(len(sent["body"]), RUN_DELIVERED_ITEM_VALUE_LENGTH)
        self.assertTrue(sent["body"].endswith("…"))  # a cut says so

    def test_values_read_as_sent(self) -> None:
        data = {"title": "Café ouvert", "tags": ["été", "x"], "note": None, "empty": ""}
        item = self._item("v1", data)
        sent = self._detail(self._run("webhook", str(item.id), self._delivery(self._webhook_body([item]))))["delivery"][
            "item"
        ]
        self.assertEqual(
            sent,
            {
                "title": "Café ouvert",
                "tags": '["été", "x"]',
                "note": None,
                "empty": None,
            },  # accents kept; nothing sent is null
        )

    def test_no_delivery_reads_as_none(self) -> None:
        detail = self._detail(self._run("webhook", str(self._item("d1").id), None))
        self.assertIsNone(detail["delivery"])  # and so no delivered item

    def test_another_accounts_delivery_is_not_read(self) -> None:
        item = self._item("e1")
        foreign = self._delivery(self._webhook_body([item]), account_id=ulid.ulid())
        detail = self._detail(self._run("webhook", str(item.id), foreign))
        self.assertIsNone(detail["delivery"])  # and so no delivered item

    def test_a_pruned_post_still_shows_what_it_sent(self) -> None:
        gone = self._item("kept", {"title": "Still here"})
        run = self._run("webhook", str(gone.id), self._delivery(self._webhook_body([gone])))
        gone.delete()  # retention pruned the post; the attempt kept its key
        detail = self._detail(run)
        self.assertIsNone(detail["feed_item"])
        self.assertEqual(detail["delivery"]["item"], {"title": "Still here"})

    def test_an_attempt_with_no_key_for_the_post_keeps_its_delivery_without_its_row(self) -> None:
        # One sent before keys were recorded, whose post was pruned before the
        # backfill: nothing left to find its row by.
        item = self._item("unkeyed")
        delivery = self._delivery(self._webhook_body([item]), keys={})
        detail = self._detail(self._run("webhook", str(item.id), delivery))
        self.assertEqual(detail["delivery"]["id"], str(delivery.id))
        self.assertIsNone(detail["delivery"]["item"])

    def test_a_body_that_isnt_its_kinds_reads_as_nothing_sent(self) -> None:
        item = self._item("g1")
        keys = {str(item.id): delivery_key(item)}
        detail = self._detail(self._run("bower", str(item.id), self._delivery({"rows": "not rows"}, keys=keys)))
        self.assertIsNotNone(detail["delivery"])  # the attempt still shows
        self.assertIsNone(detail["delivery"]["item"])  # logged, not a 500

    def test_only_the_posts_own_row_is_validated(self) -> None:
        batch = [self._item("i1", {"title": "Mine"}), self._item("i2")]
        body = self._bower_body(batch, {"c_title": "title"})
        body["rows"][1]["cells"] = "not cells"  # another post's row, broken
        detail = self._detail(self._run("bower", str(batch[0].id), self._delivery(body, items=2)))
        self.assertEqual(detail["delivery"]["item"], {"c_title": "Mine"})

    def test_a_broken_row_of_its_own_reads_as_nothing_sent(self) -> None:
        item = self._item("j1")
        body = self._bower_body([item], {"c_title": "title"})
        body["rows"][0]["cells"] = "not cells"
        detail = self._detail(self._run("bower", str(item.id), self._delivery(body)))
        self.assertIsNotNone(detail["delivery"])
        self.assertIsNone(detail["delivery"]["item"])  # logged, not a 500

    def test_a_plugin_runs_get_call_shows_with_nothing_sent(self) -> None:
        delivery = self._delivery({"ping": True})
        WatchActionDelivery.objects.filter(id=delivery.id).update(method="GET")
        run = self._run("pinger", str(self._item("h1").id), delivery)
        with CaptureQueriesContext(connection) as queries:
            detail = self._detail(run)
        self.assertEqual(detail["delivery"]["method"], "GET")  # what went out, not refused
        self.assertIsNone(detail["delivery"]["item"])  # a plugin's body has its own shape
        (read,) = [q["sql"] for q in queries if "watches_watchactiondelivery" in q["sql"]]
        loaded = read.split(" FROM ")[0]
        self.assertNotIn('"request_payload"', loaded)  # nothing reads it, so it isn't loaded
        self.assertNotIn('"entry_keys"', loaded)  # nor the keys that index it

    def test_the_delivery_is_one_read(self) -> None:
        batch = [self._item(f"f{n}", {"title": f"t{n}"}) for n in range(1, 51)]
        run = self._run(
            "bower", str(batch[-1].id), self._delivery(self._bower_body(batch, {"c_title": "title"}), items=50)
        )
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(self._detail(run)["delivery"]["item"], {"c_title": "t50"})
        delivery_reads = [q["sql"] for q in queries if "watches_watchactiondelivery" in q["sql"]]
        self.assertEqual(len(delivery_reads), 1, delivery_reads)

    def test_a_kind_without_a_reader_fails_loudly(self) -> None:
        with self.assertRaises(ValueError):
            delivered_item_values("pinger", {"ping": True}, key="rss:x")

    def test_what_it_sent_reads_by_name_where_the_step_keeps_no_order(self) -> None:
        item = self._item("o1", {"title": "t", "url": "u", "author": "a", "id": "1"})
        sent = self._detail(self._run("webhook", str(item.id), self._delivery(self._webhook_body([item]))))["delivery"][
            "item"
        ]
        self.assertEqual(list(sent), ["author", "id", "title", "url"])  # not jsonb's shortest-first

    def test_a_webhook_steps_listed_fields_come_first_in_its_order(self) -> None:
        step = WatchAction(
            kind="webhook", config={"url": "https://hooks.example.com/x", "include_fields": ["title", "url"]}
        )
        self.assertEqual(delivered_item_order(step), ["title", "url"])
        body = {
            "items": [
                {
                    "key": "rss:k",
                    "source": {"label": "s", "kind": "rss"},
                    "item": {"url": "u", "zeta": "z", "title": "t", "abc": "a"},
                }
            ]
        }
        sent = delivered_item_values("webhook", body, key="rss:k", order=delivered_item_order(step))
        self.assertEqual(list(sent or {}), ["title", "url", "abc", "zeta"])

    def test_only_a_webhook_step_has_a_kept_order(self) -> None:
        self.assertEqual(
            delivered_item_order(
                WatchAction(
                    kind="bower", config={"url": "https://bower.example.com/x", "columns": {"c_title": "title"}}
                )
            ),
            [],
        )
        self.assertEqual(delivered_item_order(None), [])

    def test_a_plugin_that_keeps_an_order_has_its_fields_in_it(self) -> None:
        class _PingerConfig(WatchActionConfigBase):
            CONFIG_KIND: ClassVar[str] = "pinger"
            fields: list[str] = []

        class _Pinger:
            kind = "pinger"

            def delivered_item_order(self, config: _PingerConfig, /) -> list[str]:
                return list(config.fields)

        step = WatchAction(kind="pinger", config={"fields": ["z", "a"]})
        with (
            mock.patch.dict(config_registry._REGISTRY, {"pinger": _PingerConfig}),
            mock.patch.dict(actions_registry._REGISTRY, {"pinger": _Pinger()}),
        ):
            self.assertEqual(delivered_item_order(step), ["z", "a"])

    def test_a_body_without_this_post_reads_as_nothing_sent(self) -> None:
        mine, other = self._item("p1"), self._item("p2")
        body = self._webhook_body([other])  # an attempt that says it carried mine, without its entry
        detail = self._detail(
            self._run("webhook", str(mine.id), self._delivery(body, keys={str(mine.id): delivery_key(mine)}))
        )
        self.assertIsNotNone(detail["delivery"])
        self.assertIsNone(detail["delivery"]["item"])

    def test_a_value_at_the_length_is_whole(self) -> None:
        item = self._item(
            "q1", {"at": "x" * RUN_DELIVERED_ITEM_VALUE_LENGTH, "over": "y" * (RUN_DELIVERED_ITEM_VALUE_LENGTH + 1)}
        )
        sent = self._detail(self._run("webhook", str(item.id), self._delivery(self._webhook_body([item]))))["delivery"][
            "item"
        ]
        self.assertEqual(sent["at"], "x" * RUN_DELIVERED_ITEM_VALUE_LENGTH)  # not cut
        self.assertEqual(
            sent["over"], "y" * (RUN_DELIVERED_ITEM_VALUE_LENGTH - 1) + "…"
        )  # one over: cut, within the length

    def test_a_plugin_that_brings_a_reader_shows_what_it_sent(self) -> None:
        class _Pinger:
            kind = "pinger"

            def delivered_item(self, delivery_body: dict[str, Any], /, *, key: str) -> dict[str, Any] | None:
                return {"pinged": delivery_body["pings"].get(key)}

        item = self._item("r1")
        body = {"pings": {delivery_key(item): "yes"}}
        with mock.patch.dict(actions_registry._REGISTRY, {"pinger": _Pinger()}):
            detail = self._detail(
                self._run("pinger", str(item.id), self._delivery(body, keys={str(item.id): delivery_key(item)}))
            )
        self.assertEqual(detail["delivery"]["item"], {"pinged": "yes"})
