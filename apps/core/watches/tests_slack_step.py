"""A Slack step's save (`kind: slack`): it records the Slack connection it
posts through and refuses one that isn't the account's Slack connection;
keeps its `fields` in the order given; names its channel as Slack gives it
on every save route, asking Slack only for a new or changed channel, the
services naming it themselves for any caller (a `channel_name` sent is
never kept); and the connection's delete is refused while a step posts
through it."""

from typing import Any

import httpx
import ulid

from integrations.models import Connection
from integrations.testing import stored_connection, stored_slack_connection
from openmagpie_schema.watch import SlackActionInput
from openmagpie_schema.watch_actions import ActionResource, SlackConfig
from openmagpie_schema.watch_enums import ActionResourceKind
from watches.models import WatchAction
from watches.services import WatchActionService, WatchService
from watches.slack_testing import SlackStepTestCase, info

GONE = httpx.Response(200, json={"ok": False, "error": "channel_not_found"})


class SlackStepSaveTests(SlackStepTestCase):
    def test_a_save_records_the_connection_and_refuses_one_that_isnt_the_accounts_slack(self) -> None:
        created = self._watch(self._step())
        self.assertEqual(created.status_code, 201, created.content)
        step = created.json()["actions"][0]
        self.assertEqual(
            WatchAction.objects.get(id=step["id"]).resource,
            ActionResource(ActionResourceKind.SLACK_CONNECTION, self.connection_id),
        )
        theirs = stored_slack_connection(str(ulid.ulid()))
        llm = stored_connection(
            account_id=self.account_id,
            kind="llm",
            settings={"api": "openai_compat", "base_url": "http://ollama.test:11434/v1", "default_model": "m"},
            secrets={"api_key": ""},
        )
        for connection_id in (str(theirs.id), str(llm.id), str(ulid.ulid())):
            with self.subTest(connection_id=connection_id):
                refused = self._watch(self._step(connection_id=connection_id))
                self.assertEqual(refused.status_code, 400, refused.content)
                message = f"there's no Slack connection {connection_id} in this account: pick another"
                self.assertEqual(refused.json()["actions"]["0"]["config"]["connection_id"], [message])

    def test_fields_keep_the_order_given_and_a_bad_step_is_refused(self) -> None:
        # Stored as jsonb, a map's keys would come back by length: a list keeps them as given.
        fields = [
            {"label": "Company", "input": "author"},
            {"label": "Fit", "input": "score"},
            {"label": "A", "input": "x"},
        ]
        step = self._watch(self._step(fields=fields)).json()["actions"][0]
        saved = WatchAction.objects.get(id=step["id"]).config["fields"]
        self.assertEqual([field["label"] for field in saved], ["Company", "Fit", "A"])
        refusals: list[tuple[dict[str, Any], str]] = [
            ({"fields": [fields[0], fields[0]]}, "label of its own"),
            ({"channel_id": "U0123ABCD"}, "starts with C or G"),
            ({"message": "a\x00b"}, "Null characters"),
        ]
        for config, words in refusals:
            with self.subTest(words=words):
                refused = self._watch(self._step(**config))
                self.assertEqual(refused.status_code, 400, refused.content)
                self.assertIn(words, str(refused.json()["actions"]["0"]["config"]))

    def test_every_save_route_names_the_channel_and_asks_slack_only_for_a_new_or_changed_one(self) -> None:
        # Created: what a client sends is replaced with Slack's name.
        with self._named(info("C0123ABCD", "launches")):
            watch = self._watch(self._step(channel_name="made-up")).json()
        step = watch["actions"][0]
        self.assertEqual(step["config"]["channel_name"], "launches")
        self.assertEqual(step["summary"]["detail"], "Slack #launches (instant)")
        # A step edit and a whole-watch edit of the same channel keep the name, without asking Slack.
        route = f"/v1/actions/{step['id']}"
        whole = {
            "name": "LLM launches",
            "is_active": False,
            "feed_ids": [],
            "actions": [{"id": step["id"], **self._step()}],
        }
        with self._named() as asked:
            edited = self.client.put(route, self._step(message="New"), format="json").json()["action"]
            replaced = self.client.put(f"/v1/watches/{watch['id']}", whole, format="json")
        self.assertEqual(asked.call_count, 0)
        self.assertEqual((edited["config"]["channel_name"], edited["config"]["message"]), ("launches", "New"))
        self.assertEqual(replaced.json()["actions"][0]["config"]["channel_name"], "launches", replaced.content)
        # A step added asks for its channel.
        with self._named(info("C0222BBBB", "brand-alerts")):
            added = self.client.post(
                f"/v1/watches/{watch['id']}/actions", self._step(channel_id="C0222BBBB"), format="json"
            )
        self.assertEqual(added.json()["action"]["config"]["channel_name"], "brand-alerts", added.content)
        # Another channel Slack doesn't answer for shows by its id.
        with self._named(httpx.ConnectError("down")):
            moved = self.client.put(route, self._step(channel_id="C0999XYZ"), format="json").json()["action"]
        self.assertEqual(moved["config"]["channel_name"], "")
        self.assertEqual(moved["summary"]["detail"], "Slack channel C0999XYZ (instant)")
        # A channel with no name kept is asked about again; Slack saying it's gone leaves it unnamed.
        with self._named(GONE) as asked:
            cleared = self.client.put(route, self._step(channel_id="C0999XYZ"), format="json").json()["action"]
        self.assertEqual((asked.call_count, cleared["config"]["channel_name"]), (1, ""))

    def test_the_services_name_the_channel_for_any_caller_and_never_keep_one_sent(self) -> None:
        def step(channel_id: str, **config: Any) -> SlackActionInput:
            return SlackActionInput(config=SlackConfig.model_validate(self._config(channel_id=channel_id, **config)))

        # A watch made straight through the service (as the seed does), no view.
        with self._named(info("C0123ABCD", "launches")):
            watch = WatchService(account_id=self.account_id).create(
                user_id=self.user_id, name="Seeded", feed_ids=[], actions=[step("C0123ABCD", channel_name="made-up")]
            )
        [row] = WatchAction.objects.filter(path_id=watch.initial_path_id)
        self.assertEqual(row.config["channel_name"], "launches")
        actions = WatchActionService(account_id=self.account_id)
        with self._named(info("C0999XYZ", "brand-alerts")):
            added = actions.add(path_id=str(watch.initial_path_id), action=step("C0999XYZ", channel_name="spoofed"))
        self.assertEqual(added.config["channel_name"], "brand-alerts")
        # The same channel again: its saved name kept, the one sent dropped, Slack not asked.
        with self._named() as asked:
            edited = actions.set_config(row, spec=step("C0123ABCD", channel_name="spoofed", message="New"))
        self.assertEqual((edited.config["channel_name"], asked.call_count), ("launches", 0))

    def test_the_connections_delete_is_refused_while_a_step_posts_through_it(self) -> None:
        watch = self._watch(self._step()).json()
        route = f"/v1/connections/{self.connection_id}"
        refused = self.client.delete(route)
        self.assertEqual(refused.status_code, 409, refused.content)
        body = refused.json()
        self.assertEqual((body["error"], body["watch_count"]), ("slack_connection_in_use", 1))
        self.assertEqual(
            body["detail"],
            "Used in 1 watch (LLM launches). "
            "Point the steps that post through it at another Slack connection, or remove them, first.",
        )
        used = self.client.get(f"{route}/used-by").json()
        self.assertEqual(used["watches"], body["watches"])
        # With the step gone, it deletes.
        self.client.delete(f"/v1/actions/{watch['actions'][0]['id']}")
        self.assertEqual(self.client.delete(route).status_code, 204)
        self.assertFalse(Connection.objects.filter(id=self.connection_id).exists())
