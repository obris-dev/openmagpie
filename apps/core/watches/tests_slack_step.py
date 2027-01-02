"""A Slack step's save (`kind: slack`): it records the Slack connection it
posts through and refuses one that isn't the account's Slack connection;
posts to exactly one channel or person; keeps its `fields` in the order
given; names its channel (or person) as Slack gives it on every save route,
asking Slack only for a new or changed one, the services naming it
themselves for any caller (a recipient's `name` sent is never kept); and the
connection's delete is refused while a step posts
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
from watches.slack_testing import SlackStepTestCase, info, to_channel, to_user, user_info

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
            ({"recipient": to_channel("launches")}, "starts with C or G"),
            ({"recipient": to_channel("U0123ABCD")}, "a person's id: use `kind: user`"),
            ({"recipient": to_user("C0123ABCD")}, "a channel's id: use `kind: channel`"),
            ({"recipient": to_user("D0123ABCD")}, "a direct message's id"),
            ({"recipient": to_user("ada")}, "starts with U or W"),
            ({"recipient": to_user("U" + "A" * 64)}, "starts with U or W"),
            (
                {"recipient": {"kind": "person", "id": "U0123ABCD"}},
                "`kind` is `channel` or `user` (a person is `user`)",
            ),
            ({"recipient": {"id": "U0123ABCD"}}, "`kind` is `channel` or `user`"),
            ({"recipient": "C0123ABCD"}, "give the recipient as an object"),
            ({"recipient": None}, "give the recipient as an object"),
            ({"message": "a\x00b"}, "Null characters"),
        ]
        for config, words in refusals:
            with self.subTest(words=words):
                refused = self._watch(self._step(**config))
                self.assertEqual(refused.status_code, 400, refused.content)
                self.assertIn(words, str(refused.json()["actions"]["0"]["config"]))
        # A wrong id is refused under the recipient's id, where a form shows it.
        refused = self._watch(self._step(recipient=to_user("C0123ABCD"))).json()["actions"]["0"]["config"]
        self.assertIn("recipient.user.id", refused)

    def test_every_save_route_names_the_channel_and_asks_slack_only_for_a_new_or_changed_one(self) -> None:
        # Created: what a client sends is replaced with Slack's name.
        with self._named(info("C0123ABCD", "launches")):
            watch = self._watch(self._step(recipient=to_channel("C0123ABCD", "made-up"))).json()
        step = watch["actions"][0]
        self.assertEqual(step["config"]["recipient"], to_channel("C0123ABCD", "launches"))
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
        self.assertEqual((edited["config"]["recipient"]["name"], edited["config"]["message"]), ("launches", "New"))
        self.assertEqual(replaced.json()["actions"][0]["config"]["recipient"]["name"], "launches", replaced.content)
        # A step added asks for its channel.
        with self._named(info("C0222BBBB", "brand-alerts")):
            added = self.client.post(
                f"/v1/watches/{watch['id']}/actions", self._step(recipient=to_channel("C0222BBBB")), format="json"
            )
        self.assertEqual(added.json()["action"]["config"]["recipient"]["name"], "brand-alerts", added.content)
        # Another channel Slack doesn't answer for shows by its id.
        with self._named(httpx.ConnectError("down")):
            moved = self.client.put(route, self._step(recipient=to_channel("C0999XYZ")), format="json").json()["action"]
        self.assertEqual(moved["config"]["recipient"]["name"], "")
        self.assertEqual(moved["summary"]["detail"], "Slack channel C0999XYZ (instant)")
        # A channel with no name kept is asked about again; Slack saying it's gone leaves it unnamed.
        with self._named(GONE) as asked:
            cleared = self.client.put(route, self._step(recipient=to_channel("C0999XYZ")), format="json").json()[
                "action"
            ]
        self.assertEqual((asked.call_count, cleared["config"]["recipient"]["name"]), (1, ""))

    def test_a_step_to_a_user_is_named_as_people_see_them_and_a_switch_asks_again(self) -> None:
        with self._named(user_info("U0123ABCD", "Ada")) as asked:
            step = self._watch(self._step(recipient=to_user("U0123ABCD", "made-up"))).json()["actions"][0]
        self.assertEqual(asked.call_args.kwargs["params"], {"user": "U0123ABCD"})
        self.assertEqual(step["config"]["recipient"], to_user("U0123ABCD", "Ada"))
        self.assertEqual(step["summary"]["detail"], "Slack @Ada (instant)")
        route = f"/v1/actions/{step['id']}"
        with self._named() as asked:
            kept = self.client.put(route, self._step(recipient=to_user("U0123ABCD")), format="json")
        self.assertEqual((asked.call_count, kept.json()["action"]["config"]["recipient"]["name"]), (0, "Ada"))
        # To a channel now: the channel's name is asked for by conversations.info.
        with self._named(info("C0123ABCD", "launches")) as asked:
            moved = self.client.put(route, self._step(), format="json").json()["action"]
        self.assertEqual(asked.call_args.kwargs["params"], {"channel": "C0123ABCD"})
        self.assertEqual(moved["config"]["recipient"], to_channel("C0123ABCD", "launches"))
        # A person Slack doesn't answer for shows by their id.
        with self._named(httpx.ConnectError("down")):
            unnamed = self.client.put(route, self._step(recipient=to_user("W0999XYZ")), format="json")
        self.assertEqual(unnamed.json()["action"]["summary"]["detail"], "Slack person W0999XYZ (instant)")

    def test_the_services_name_the_channel_for_any_caller_and_never_keep_one_sent(self) -> None:
        def step(channel_id: str, name: str = "", **config: Any) -> SlackActionInput:
            recipient = to_channel(channel_id, name)
            return SlackActionInput(config=SlackConfig.model_validate(self._config(recipient=recipient, **config)))

        # A watch made straight through the service (as the seed does), no view.
        with self._named(info("C0123ABCD", "launches")):
            watch = WatchService(account_id=self.account_id).create(
                user_id=self.user_id, name="Seeded", feed_ids=[], actions=[step("C0123ABCD", "made-up")]
            )
        [row] = WatchAction.objects.filter(path_id=watch.initial_path_id)
        self.assertEqual(row.config["recipient"]["name"], "launches")
        actions = WatchActionService(account_id=self.account_id)
        with self._named(info("C0999XYZ", "brand-alerts")):
            added = actions.add(path_id=str(watch.initial_path_id), action=step("C0999XYZ", "spoofed"))
        self.assertEqual(added.config["recipient"]["name"], "brand-alerts")
        # The same channel again: its saved name kept, the one sent dropped, Slack not asked.
        with self._named() as asked:
            edited = actions.set_config(row, spec=step("C0123ABCD", "spoofed", message="New"))
        self.assertEqual((edited.config["recipient"]["name"], asked.call_count), ("launches", 0))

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
