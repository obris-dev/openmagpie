"""`magpie watch action auth`: a webhook step's auth set or cleared as one
setting, its secret never taken from argv, an old header of the same name
removed in the same save. Stdlib `unittest`; run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

import typer

from openmagpie.commands._shared import errors
from openmagpie.commands._shared.webhook_auth import AuthChoice
from openmagpie.commands.watch import _action_auth
from openmagpie_schema.watch import WatchActionMutationResponse, WatchActionWire, build_watch_action_wire

URL = "https://hooks.example.com/***"


def _webhook(**config: object) -> WatchActionWire:
    return build_watch_action_wire(
        id="act1",
        kind="webhook",
        rank=1,
        config={"url": URL, "delivery": "instant", "fields": {}, **config},
    )


class ActionAuthTests(unittest.TestCase):
    def _run(
        self,
        kind: AuthChoice,
        *,
        read: str = "tok",
        current: WatchActionWire | None = None,
        older_server: bool = False,
        tty: bool = True,
        **options: Any,
    ) -> mock.Mock:
        current = current or _webhook(headers={"Authorization": "***", "X-Team": "***"})
        api = self.api = mock.Mock()
        api.get_action.return_value = current

        def edit(action_id: str, kind: str, config: dict, *, dry_run: bool) -> WatchActionMutationResponse:
            # The server answers with what it kept: an older one drops `auth`.
            kept = {key: value for key, value in config.items() if not (older_server and key == "auth")}
            action = build_watch_action_wire(id=action_id, kind=kind, rank=1, config=kept)
            return WatchActionMutationResponse(dry_run=dry_run, action=action)

        api.edit_action.side_effect = edit
        ctx = mock.Mock()
        ctx.api.watch = api
        stdin = mock.Mock()
        stdin.isatty.return_value = tty
        args = {"username": None, "header": None, "dry_run": False, "yes": True, **options}
        with (
            mock.patch.object(_action_auth, "app_ctx", return_value=ctx),
            mock.patch.object(_action_auth, "_read_secret", return_value=read) as reader,
            mock.patch.object(_action_auth.sys, "stdin", stdin),
            mock.patch.object(_action_auth, "console") as console,
            mock.patch.object(errors, "console", new=console),
            mock.patch("openmagpie.commands.watch._actions.console"),
            mock.patch("openmagpie.commands.watch._actions._print_action_detail"),
            mock.patch.object(_action_auth, "_print_action_detail") as detail,
        ):
            self.reader, self.console, self.detail = reader, console, detail
            _action_auth.action_auth.__wrapped__("act1", kind, **args)
        return api

    def _sent(self) -> dict:
        _, kind, config = self.api.edit_action.call_args.args
        self.assertEqual(kind, "webhook")
        return config

    def _refused(self, kind: AuthChoice, **kwargs: Any) -> None:
        with self.assertRaises(typer.Exit):
            self._run(kind, **kwargs)
        self.api.edit_action.assert_not_called()

    def test_bearer_reads_the_token_hidden_and_replaces_the_old_header(self) -> None:
        self._run(AuthChoice.BEARER)
        self.reader.assert_called_once()
        sent = self._sent()
        self.assertEqual(sent["auth"], {"kind": "bearer", "token": "tok"})
        self.assertEqual(sent["headers"], {"X-Team": "***"})
        self.assertEqual(
            self.console.warn.call_args.args[0],
            "This removes the step's Authorization header.",
        )

    def test_basic_and_api_key_take_their_own_option(self) -> None:
        self._run(AuthChoice.BASIC, read="pw", username="ops")
        self.assertEqual(self._sent()["auth"], {"kind": "basic", "password": "pw", "username": "ops"})
        self._run(AuthChoice.API_KEY, read="k1", header="X-API-Key")
        self.assertEqual(self._sent()["auth"], {"kind": "api_key", "key": "k1", "header": "X-API-Key"})
        # A key in its own header leaves the Authorization header alone.
        self.assertEqual(self._sent()["headers"], {"Authorization": "***", "X-Team": "***"})

    def test_none_clears_it_without_asking_for_a_secret(self) -> None:
        self._run(AuthChoice.NONE, current=_webhook(auth={"kind": "bearer", "token": "***"}))
        self.reader.assert_not_called()
        self.assertIsNone(self._sent()["auth"])

    def test_an_option_for_another_kind_or_a_missing_one_is_refused(self) -> None:
        self._refused(AuthChoice.BEARER, username="ops")
        self.assertEqual(self.console.error.call_args.args[0], "--username is only for basic.")
        self._refused(AuthChoice.BASIC)
        self.assertEqual(self.console.error.call_args.args[0], "basic needs --username.")
        self._refused(AuthChoice.API_KEY)
        self.assertEqual(self.console.error.call_args.args[0], "api-key needs --header.")

    def test_an_empty_secret_or_a_step_of_another_kind_is_refused(self) -> None:
        self._refused(AuthChoice.BEARER, read="")
        self.assertEqual(self.console.error.call_args.args[0], "No token.")
        log = build_watch_action_wire(id="act1", kind="log", rank=1, config={"delivery": "instant", "fields": {}})
        self._refused(AuthChoice.BEARER, current=log)
        self.assertEqual(
            self.console.error.call_args.args[0], "Action act1 is a log step. Only webhook steps have auth."
        )

    def test_a_step_sending_to_a_saved_webhook_points_at_that_webhooks_auth(self) -> None:
        pointer = build_watch_action_wire(
            id="act1", kind="webhook", rank=1, config={"webhook_id": "wh1", "delivery": "instant", "fields": {}}
        ).model_copy(update={"resource_name": "Hiring alerts"})
        with self.assertRaises(typer.Exit):
            self._run(AuthChoice.BEARER, current=pointer)
        self.assertEqual(
            self.console.error.call_args.args[0],
            "Action act1 sends to saved webhook Hiring alerts (wh1), whose auth it uses. To change it for every step that sends "
            "there: `magpie webhook auth wh1 bearer`. To give this step its own URL and auth instead: "
            "`magpie watch action edit act1`.",
        )
        # The kind's options, as typed, go into the command it suggests.
        with self.assertRaises(typer.Exit):
            self._run(AuthChoice.BASIC, current=pointer, username="ops")
        self.assertIn("`magpie webhook auth wh1 basic --username ops`", self.console.error.call_args.args[0])
        # Quoted so it pastes as typed.
        with self.assertRaises(typer.Exit):
            self._run(AuthChoice.BASIC, current=pointer, username="ops team")
        self.assertIn("`magpie webhook auth wh1 basic --username 'ops team'`", self.console.error.call_args.args[0])
        self.reader.assert_not_called()
        self.api.edit_action.assert_not_called()

    def test_a_step_whose_saved_webhook_is_gone_is_pointed_at_its_own_url(self) -> None:
        gone = build_watch_action_wire(
            id="act1", kind="webhook", rank=1, config={"webhook_id": "wh1", "delivery": "instant", "fields": {}}
        )
        with self.assertRaises(typer.Exit):
            self._run(AuthChoice.BEARER, current=gone)
        self.assertEqual(
            self.console.error.call_args.args[0],
            "Action act1 sends to a saved webhook that's gone (wh1). Give it a URL of its own: "
            "`magpie watch action edit act1`.",
        )
        self.api.edit_action.assert_not_called()

    def test_an_older_server_that_drops_auth_is_refused_before_anything_is_applied(self) -> None:
        with self.assertRaises(typer.Exit):
            self._run(AuthChoice.BEARER, older_server=True)
        self.assertIn("doesn't support webhook auth yet", self.console.error.call_args.args[0])
        self.assertEqual([call.kwargs["dry_run"] for call in self.api.edit_action.call_args_list], [True])

    def test_an_auth_that_wont_validate_is_refused_before_any_header_is_removed(self) -> None:
        self._refused(AuthChoice.API_KEY, header="")
        self.console.warn.assert_not_called()

    def test_a_header_saved_in_another_case_is_removed_by_its_own_name(self) -> None:
        self._run(AuthChoice.BEARER, current=_webhook(headers={"authorization": "***"}))
        self.assertEqual(self._sent()["headers"], {})
        self.assertEqual(
            self.console.warn.call_args.args[0],
            "This removes the step's authorization header.",
        )

    def test_says_what_it_set_or_cleared(self) -> None:
        self._run(AuthChoice.BEARER)
        self.assertEqual(self.detail.call_args.kwargs["title"], "Set bearer auth on action act1:")
        self._run(AuthChoice.NONE, current=_webhook(auth={"kind": "bearer", "token": "***"}))
        self.assertEqual(self.detail.call_args.kwargs["title"], "Cleared the auth on action act1:")

    def test_none_on_a_step_without_auth_changes_nothing(self) -> None:
        self._run(AuthChoice.NONE, current=_webhook())
        self.api.edit_action.assert_not_called()
        self.assertEqual(self.console.warn.call_args.args[0], "Nothing to do: action act1 has no auth.")

    def test_the_hidden_prompt_says_whose_secret_it_is(self) -> None:
        self._run(AuthChoice.BEARER)
        self.assertEqual(self.reader.call_args.kwargs["hint"], "The bearer token for action act1.")

    def test_piped_input_without_yes_is_refused(self) -> None:
        self._refused(AuthChoice.BEARER, tty=False, yes=False)
        self.reader.assert_not_called()

    def test_a_dry_run_only_previews(self) -> None:
        self._run(AuthChoice.BEARER, dry_run=True, yes=False)
        self.assertEqual([call.kwargs["dry_run"] for call in self.api.edit_action.call_args_list], [True])


if __name__ == "__main__":
    unittest.main()
