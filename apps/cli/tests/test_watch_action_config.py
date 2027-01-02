"""`magpie watch action config`: one value changed through the shared preview
and confirm, a secret never taken from argv, a value typed as the one it
replaces. Stdlib `unittest`; run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

import typer

from openmagpie.commands.watch import _action_config
from openmagpie_schema.watch import WatchActionMutationResponse, WatchActionWire, build_watch_action_wire

MASKED_URL = "https://api.example.io/***"
NEW_URL = "https://api.example.io/v1/signals/S/ingest/tok_new"


def _bower(columns: dict | None = None) -> WatchActionWire:
    return build_watch_action_wire(
        id="act1",
        kind="bower",
        rank=1,
        config={
            "url": MASKED_URL,
            "columns": columns or {"f_title": "title"},
            "delivery": "instant",
            "digest_interval_seconds": 0,
        },
    )


class _ConfigCase(unittest.TestCase):
    """Runs `action config` against a faked API; what it did is on `api`,
    `console` and `reader`."""

    api: mock.Mock
    console: mock.Mock
    reader: mock.Mock

    def _run(
        self,
        key: str | None,
        value: str | None = None,
        *,
        read: str = "",
        tty: bool = True,
        current: WatchActionWire | None = None,
        **options: bool,
    ) -> mock.Mock:
        current = current or _bower()
        api = self.api = mock.Mock()
        api.get_action.return_value = current
        api.edit_action.side_effect = lambda *args, dry_run: WatchActionMutationResponse(
            dry_run=dry_run, action=current
        )
        ctx = mock.Mock()
        ctx.api.watch = api
        stdin = mock.Mock()
        stdin.isatty.return_value = tty
        args = {"secret": False, "dry_run": False, "yes": True, **options}
        with (
            mock.patch.object(_action_config, "app_ctx", return_value=ctx),
            mock.patch.object(_action_config, "_read_secret", return_value=read) as reader,
            mock.patch.object(_action_config.sys, "stdin", stdin),
            mock.patch.object(_action_config, "console") as console,
            mock.patch("openmagpie.commands.watch._actions.console"),
            mock.patch("openmagpie.commands.watch._actions._print_action_detail"),
            mock.patch.object(_action_config, "_print_action_detail"),
        ):
            self.reader, self.console = reader, console
            _action_config.action_config.__wrapped__("act1", key, value, **args)
        return api


class ActionConfigTests(_ConfigCase):
    def _sent(self) -> dict:
        action_id, kind, config = self.api.edit_action.call_args.args
        self.assertEqual((action_id, kind), ("act1", "bower"))
        return config

    def _refused(self, *args: Any, **kwargs: Any) -> None:
        with self.assertRaises(typer.Exit):
            self._run(*args, **kwargs)
        self.api.edit_action.assert_not_called()

    def test_a_secret_is_read_hidden_and_only_it_changes(self) -> None:
        self._run("url", read=NEW_URL, secret=True)
        self.reader.assert_called_once()
        config = self._sent()
        # FAILS if the value is not set or the rest of the config is dropped.
        self.assertEqual(config["url"], NEW_URL)
        self.assertEqual(config["columns"], {"f_title": "title"})

    def test_a_secret_given_as_an_argument_is_refused_before_anything(self) -> None:
        # FAILS if --secret takes its value from argv (shell history, ps).
        self._refused("url", NEW_URL, secret=True)
        self.reader.assert_not_called()

    def test_a_masked_key_without_secret_is_refused_before_anything(self) -> None:
        # FAILS if a key the server masks can be set without --secret.
        for value in (NEW_URL, None):
            with self.subTest(value=value):
                self._refused("url", value)
                self.reader.assert_not_called()
        self.assertIn("--secret", self.console.error.call_args.args[0])

    def test_a_secret_is_kept_as_text(self) -> None:
        # A key whose current value is a number, so only --secret keeps it text.
        self._run("digest_interval_seconds", read="300", secret=True)
        # FAILS if a secret that looks like a number is typed as one.
        self.assertEqual(self._sent()["digest_interval_seconds"], "300")

    def test_the_change_goes_through_preview_then_apply(self) -> None:
        self._run("digest_interval_seconds", "300")
        dry_runs = [c.kwargs["dry_run"] for c in self.api.edit_action.call_args_list]
        # FAILS if the change skips the shared preview and confirm.
        self.assertEqual(dry_runs, [True, False])

    def test_a_dry_run_only_previews(self) -> None:
        self._run("digest_interval_seconds", "300", dry_run=True)
        self.assertEqual([c.kwargs["dry_run"] for c in self.api.edit_action.call_args_list], [True])

    def test_a_value_takes_the_type_it_replaces(self) -> None:
        self._run("digest_interval_seconds", "300")
        self.assertEqual(self._sent()["digest_interval_seconds"], 300)
        self._run("columns.f_title", "123")
        # FAILS if a text value that looks like a number becomes one.
        self.assertEqual(self._sent()["columns"]["f_title"], "123")

    def test_null_clears_a_value_it_replaces(self) -> None:
        pinned = build_watch_action_wire(
            id="act1", kind="semantic_filter", rank=1, config={"instructions": "x", "connection_id": "conn1"}
        )
        self._run("connection_id", "null", current=pinned)
        config = self.api.edit_action.call_args.args[2]
        # FAILS (the text "null") if a step can't be put back on the default LLM.
        self.assertIsNone(config["connection_id"])

    def test_null_is_each_settings_own_default(self) -> None:
        pinned = build_watch_action_wire(
            id="act1",
            kind="semantic_filter",
            rank=1,
            config={"instructions": "x", "engine": {"kind": "", "model": "big"}, "threshold": 0.5},
        )
        for key, default in (("engine.model", ""), ("threshold", 0.8)):
            with self.subTest(key=key):
                self._run(key, "null", current=pinned)
                parent, leaf = self.api.edit_action.call_args.args[2], key
                if "." in key:
                    head, leaf = key.split(".")
                    parent = parent[head]
                # FAILS (None, which the model refuses) if null isn't the setting's default.
                self.assertEqual(parent[leaf], default)

    def test_null_is_text_in_a_map_and_refused_where_it_cant_be(self) -> None:
        self._run("columns.f_who", "null")
        self.assertEqual(self._sent()["columns"]["f_who"], "null")
        saved = build_watch_action_wire(
            id="act1", kind="bower", rank=1, config={"signal_id": "sig1", "columns": {"f_title": "title"}}
        )
        self._refused("signal_id", "null", current=saved)
        self._refused(
            "instructions",
            "null",
            current=build_watch_action_wire(id="act1", kind="semantic_filter", rank=1, config={"instructions": "x"}),
        )

    def test_a_new_key_in_a_map_of_text_stays_text(self) -> None:
        self._run("columns.f_flag", "true")
        self.assertEqual(self._sent()["columns"], {"f_title": "title", "f_flag": "true"})

    def test_another_steps_output_pasted_into_a_map_is_an_object(self) -> None:
        # The map's other entries are text, but an input that reads as an object is one.
        self._run("columns.c_who", '{"step": "01EXT", "field": "company"}')
        self.assertEqual(self._sent()["columns"]["c_who"], {"step": "01EXT", "field": "company"})

    def test_an_input_that_was_an_object_can_go_back_to_an_item_field(self) -> None:
        self._run("columns.f_title", "title", current=_bower({"f_title": {"step": "01EXT", "field": "company"}}))
        self.assertEqual(self._sent()["columns"]["f_title"], "title")

    def test_an_object_is_replaced_by_json(self) -> None:
        self._run("columns", '{"c_title": "title"}')
        self.assertEqual(self._sent()["columns"], {"c_title": "title"})

    def test_a_value_of_the_wrong_type_is_refused(self) -> None:
        for key, value in (("digest_interval_seconds", "abc"), ("columns", "title")):
            with self.subTest(key=key):
                self._refused(key, value)

    def test_a_bad_value_is_a_config_error_not_a_version_mismatch(self) -> None:
        with mock.patch.object(_action_config, "_abort_union_validation_error", side_effect=typer.Exit(1)) as abort:
            self._refused("delivery", "weekly")
        # FAILS if the config is not checked before the API call.
        abort.assert_called_once()

    def test_a_bad_path_is_refused_before_reading(self) -> None:
        for key in ("url.host", "columns.", ".x"):
            with self.subTest(key=key):
                self._refused(key)
                self.reader.assert_not_called()

    def test_piped_input_needs_yes_and_is_refused_before_reading(self) -> None:
        self._refused("url", tty=False, yes=False, secret=True)
        self.reader.assert_not_called()
        self._run("url", read=NEW_URL, tty=False, yes=True, secret=True)
        self.assertEqual(self._sent()["url"], NEW_URL)

    def test_no_key_shows_the_config_and_changes_nothing(self) -> None:
        self._run(None)
        shown = self.console.log.call_args.args[0]
        self.assertIn(MASKED_URL, shown)
        self.api.edit_action.assert_not_called()


class TargetSwitchTests(_ConfigCase):
    """A step sends to its own URL or a saved resource, never both: setting
    one side's key clears the other."""

    def _sent(self) -> dict[str, Any]:
        return self.api.edit_action.call_args.args[2]

    def test_a_saved_signal_replaces_its_own_url(self) -> None:
        self._run("signal_id", "01MA0N93RJQ75YWR940K79F7QG")
        self.assertEqual((self._sent()["signal_id"], self._sent()["url"]), ("01MA0N93RJQ75YWR940K79F7QG", None))
        self.console.hint.assert_called_once_with("Cleared its own url: it sends to the saved one now.")

    def test_its_own_url_is_a_secret_even_with_none_to_mask(self) -> None:
        # Pointing at a saved signal, the step has no URL to mask, but its own
        # URL carries a token: never from argv, never typed in the clear.
        pointer = build_watch_action_wire(
            id="act1",
            kind="bower",
            rank=1,
            config={"signal_id": "01MA0N93RJQ75YWR940K79F7QG", "columns": {"f_title": "title"}, "delivery": "instant"},
        )
        with self.assertRaises(typer.Exit):
            self._run("url", NEW_URL, current=pointer)
        self.api.edit_action.assert_not_called()
        self.reader.assert_not_called()

    def test_its_own_url_replaces_a_saved_signal(self) -> None:
        pointer = build_watch_action_wire(
            id="act1",
            kind="bower",
            rank=1,
            config={"signal_id": "01MA0N93RJQ75YWR940K79F7QG", "columns": {"f_title": "title"}, "delivery": "instant"},
        )
        self._run("url", secret=True, read=NEW_URL, current=pointer)
        self.assertEqual((self._sent()["url"], self._sent()["signal_id"]), (NEW_URL, None))
        self.console.hint.assert_called_once_with("Cleared signal_id: it sends to its own URL now.")

    def test_a_saved_webhook_clears_its_own_target_auth_sent_cleared(self) -> None:
        own = build_watch_action_wire(
            id="act1",
            kind="webhook",
            rank=1,
            config={
                "url": MASKED_URL,
                "method": "PUT",
                "auth": {"kind": "bearer", "token": "***"},
                "delivery": "instant",
                "fields": {},
            },
        )
        self._run("webhook_id", "01MA0N93RJQ75YWR940K79F7QH", current=own)
        sent = self._sent()
        self.assertEqual(
            (sent["webhook_id"], sent["url"], sent["method"], sent["headers"], sent["auth"]),
            ("01MA0N93RJQ75YWR940K79F7QH", None, "POST", {}, None),
        )
        # Sent as `auth: null`, not left out: the server keeps an auth left out.
        self.assertIn("auth", sent)


class SlackRecipientTests(_ConfigCase):
    """A Slack step moves between a channel and a user in one call: its
    `recipient` is one object, so no other side needs clearing."""

    def _slack(self) -> WatchActionWire:
        return build_watch_action_wire(
            id="act1",
            kind="slack",
            rank=1,
            config={"connection_id": "c9", "recipient": {"kind": "channel", "id": "C0123ABCD", "name": "launches"}},
        )

    def test_the_recipient_switches_to_a_user_in_one_call(self) -> None:
        self._run("recipient", '{"kind": "user", "id": "U0123ABCD"}', current=self._slack())
        self.assertEqual(self.api.edit_action.call_args.args[2]["recipient"], {"kind": "user", "id": "U0123ABCD"})
        self.console.hint.assert_not_called()

    def test_the_recipients_id_alone_changes_within_its_kind(self) -> None:
        self._run("recipient.id", "C0999XYZ", current=self._slack())
        self.assertEqual(self.api.edit_action.call_args.args[2]["recipient"]["id"], "C0999XYZ")

    def test_a_users_id_on_a_channel_is_refused_before_any_call(self) -> None:
        with mock.patch.object(_action_config, "_abort_union_validation_error", side_effect=typer.Exit(1)) as abort:
            with self.assertRaises(typer.Exit):
                self._run("recipient.id", "U0123ABCD", current=self._slack())
        abort.assert_called_once()
        self.api.edit_action.assert_not_called()


if __name__ == "__main__":
    unittest.main()
