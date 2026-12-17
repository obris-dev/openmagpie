"""`magpie webhook`: the shared auth helper, `webhook auth` (the secret read
hidden, a same-name header removed) and `webhook test` (one line on what came
back). Stdlib `unittest`; run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import contextlib
import unittest
from importlib import resources
from typing import Any
from unittest import mock

import typer
from pydantic import ValidationError

from openmagpie.commands._shared import errors
from openmagpie.commands._shared.webhook_auth import AuthChoice, apply_auth, auth_option_problem
from openmagpie.commands.watch import _actions
from openmagpie.commands.webhook import _auth, _crud, _render, _send_test
from openmagpie.http import ApiError
from openmagpie_schema.watch import build_watch_action_wire
from openmagpie_schema.webhooks import WebhookInput, WebhookMutationResponse, WebhookTestResponse, WebhookWire

URL = "https://hooks.example.com/***"


def _wire(**fields: Any) -> WebhookWire:
    return WebhookWire.model_validate(
        {
            "id": "wh1",
            "name": "Hiring alerts",
            "url": URL,
            "headers": {"Authorization": "***"},
            "user_id": "u1",
            **fields,
        }
    )


class ApplyAuthTests(unittest.TestCase):
    def test_sets_the_kind_and_removes_the_header_it_sends(self) -> None:
        target: dict[str, Any] = {"headers": {"authorization": "***", "X-Team": "***"}}
        removed = apply_auth(target, AuthChoice.BEARER, secret="tok", username=None, header=None)
        self.assertEqual(removed, ["authorization"])
        self.assertEqual(target, {"headers": {"X-Team": "***"}, "auth": {"kind": "bearer", "token": "tok"}})

    def test_a_key_in_its_own_header_leaves_authorization_alone(self) -> None:
        target: dict[str, Any] = {"headers": {"Authorization": "***"}}
        self.assertEqual(apply_auth(target, AuthChoice.API_KEY, secret="k", username=None, header="X-API-Key"), [])
        self.assertEqual(target["auth"], {"kind": "api_key", "header": "X-API-Key", "key": "k"})

    def test_none_clears_and_a_bad_auth_raises_before_any_change(self) -> None:
        target: dict[str, Any] = {"auth": {"kind": "bearer", "token": "***"}}
        apply_auth(target, AuthChoice.NONE, secret="", username=None, header=None)
        self.assertIsNone(target["auth"])
        kept: dict[str, Any] = {"headers": {"Authorization": "***"}}
        with self.assertRaises(ValidationError):
            apply_auth(kept, AuthChoice.API_KEY, secret="k", username=None, header="")
        self.assertEqual(kept, {"headers": {"Authorization": "***"}})

    def test_each_option_goes_with_its_kind(self) -> None:
        self.assertEqual(auth_option_problem(AuthChoice.BASIC, username=None, header=None), "basic needs --username.")
        self.assertEqual(
            auth_option_problem(AuthChoice.BEARER, username="ops", header=None), "--username is only for basic."
        )
        self.assertIsNone(auth_option_problem(AuthChoice.API_KEY, username=None, header="X-Key"))


class WebhookAuthTests(unittest.TestCase):
    def _run(self, kind: AuthChoice, *, read: str = "tok", current: WebhookWire | None = None, **options: Any) -> None:
        current = current or _wire()
        api = self.api = mock.Mock()
        api.webhook.get.return_value = current
        api.webhook.update.side_effect = lambda webhook_id, body, *, dry_run: WebhookMutationResponse.model_validate(
            {**current.model_dump(), **body, "dry_run": dry_run}
        )
        stdin = mock.Mock()
        stdin.isatty.return_value = True
        args = {"username": None, "header": None, "dry_run": False, "yes": True, **options}
        with (
            mock.patch.object(_auth, "app_ctx", return_value=mock.Mock(api=api)),
            mock.patch.object(_auth, "_read_secret", return_value=read) as reader,
            mock.patch.object(_auth.sys, "stdin", stdin),
            mock.patch.object(_auth, "console") as console,
            mock.patch.object(errors, "console", new=console),
            mock.patch.object(_crud, "console") as done,
            mock.patch.object(_crud, "_print_webhook"),
        ):
            self.reader, self.console, self.done = reader, console, done
            _auth.webhook_auth.__wrapped__("wh1", kind, **args)

    def _sent(self) -> dict:
        return self.api.webhook.update.call_args.args[1]

    def test_reads_the_secret_hidden_and_removes_the_old_header(self) -> None:
        self._run(AuthChoice.BEARER)
        self.assertEqual(self.reader.call_args.kwargs["hint"], "The bearer token for webhook Hiring alerts.")
        self.assertEqual(self._sent()["auth"], {"kind": "bearer", "token": "tok"})
        self.assertEqual(self._sent()["headers"], {})
        self.assertEqual(self.console.warn.call_args.args[0], "This removes the webhook's Authorization header.")
        self.assertEqual([c.kwargs["dry_run"] for c in self.api.webhook.update.call_args_list], [True, False])

    def test_none_on_a_webhook_without_auth_changes_nothing(self) -> None:
        self._run(AuthChoice.NONE)
        self.api.webhook.update.assert_not_called()
        self.assertEqual(self.console.warn.call_args.args[0], "Nothing to do: webhook Hiring alerts has no auth.")

    def test_says_what_it_set_as_watch_action_auth_does(self) -> None:
        self._run(AuthChoice.BEARER)
        self.assertEqual(self.done.success.call_args.args[0], "Set bearer auth on webhook Hiring alerts (wh1)")
        self._run(AuthChoice.NONE, current=_wire(auth={"kind": "bearer", "token": "***"}))
        self.assertEqual(self.done.success.call_args.args[0], "Cleared the auth on webhook Hiring alerts (wh1)")

    def test_basic_and_an_api_key(self) -> None:
        self._run(AuthChoice.BASIC, read="pw", username="ops")
        self.assertEqual(self._sent()["auth"], {"kind": "basic", "username": "ops", "password": "pw"})
        # A key in its own header leaves Authorization as it was.
        self._run(AuthChoice.API_KEY, read="k1", header="X-API-Key")
        self.assertEqual(
            (self._sent()["auth"], self._sent()["headers"]),
            ({"kind": "api_key", "header": "X-API-Key", "key": "k1"}, {"Authorization": "***"}),
        )
        self.assertEqual(self.reader.call_args.kwargs["hint"], "The api-key key for webhook Hiring alerts.")

    def test_a_saved_webhook_todays_checks_refuse_is_said_not_sent(self) -> None:
        with self.assertRaises(typer.Exit):
            self._run(AuthChoice.BEARER, current=_wire(url="ftp://hooks.example.com/***"))
        self.api.webhook.update.assert_not_called()

    def test_an_empty_secret_is_refused(self) -> None:
        with self.assertRaises(typer.Exit):
            self._run(AuthChoice.BEARER, read="")
        self.assertEqual(self.console.error.call_args.args[0], "No token.")
        self.api.webhook.update.assert_not_called()


class TemplateTests(unittest.TestCase):
    def test_no_template_says_to_pipe_itself_into_create(self) -> None:
        # `create` refuses the unmodified template, so that line would always fail.
        for noun in ("feed", "watch", "webhook"):
            text = resources.files("openmagpie").joinpath(f"{noun}_template.yaml").read_text(encoding="utf-8")
            with self.subTest(noun=noun):
                self.assertNotIn(f"magpie {noun} template | magpie {noun} create", text)
                self.assertIn(f"magpie {noun} create -f - --yes < {noun}.yaml", text)


class ActionTemplateTests(unittest.TestCase):
    def test_says_a_webhook_step_can_send_to_a_saved_webhook(self) -> None:
        text = resources.files("openmagpie").joinpath("action_template.yaml").read_text(encoding="utf-8")
        self.assertIn("#   webhook_id: <webhook id>", text)


class WebhookEditTests(unittest.TestCase):
    def test_a_file_without_auth_sends_no_auth_so_the_saved_one_stays(self) -> None:
        api = mock.Mock()
        api.webhook.update.side_effect = lambda webhook_id, body, *, dry_run: WebhookMutationResponse.model_validate(
            {**_wire().model_dump(), **body, "dry_run": dry_run}
        )
        body = WebhookInput.model_validate({"name": "Hiring alerts", "url": URL})
        with mock.patch.object(_crud, "console"), mock.patch.object(_crud, "_print_webhook"):
            _crud._run_mutation(mock.Mock(api=api), body, webhook_id="wh1", dry_run=False, yes=True)
        sent = api.webhook.update.call_args.args[1]
        self.assertEqual(sent, {"name": "Hiring alerts", "url": URL})
        # An explicit `null` does go out (it clears).
        cleared = WebhookInput.model_validate({"name": "Hiring alerts", "url": URL, "auth": None})
        with mock.patch.object(_crud, "console"), mock.patch.object(_crud, "_print_webhook"):
            _crud._run_mutation(mock.Mock(api=api), cleared, webhook_id="wh1", dry_run=False, yes=True)
        self.assertIn("auth", api.webhook.update.call_args.args[1])


class WebhookReadEditDeleteTests(unittest.TestCase):
    def test_the_edit_seed_is_the_saved_config_masked_and_sends_back_as_it_read(self) -> None:
        wire = _wire(
            auth={"kind": "bearer", "token": "***"}, headers={"X-Team": "***"}, created_at="2026-12-16T00:00:00Z"
        )
        seed = _crud._edit_seed(wire)
        self.assertEqual(set(seed), {"name", "url", "method", "headers", "auth"})
        self.assertEqual(
            WebhookInput.model_validate(seed).model_dump(mode="json", exclude_unset=True),
            {
                "name": "Hiring alerts",
                "url": URL,
                "method": "POST",
                "headers": {"X-Team": "***"},
                "auth": {"kind": "bearer", "token": "***"},
            },
        )

    def test_the_detail_shows_how_it_signs_in(self) -> None:
        shown: dict[str, str] = {}
        key = {"kind": "api_key", "header": "X-API-Key", "key": "***"}
        for auth, expected in (
            (None, "none"),
            ({"kind": "bearer", "token": "***"}, "bearer"),
            (key, "api_key (X-API-Key)"),
        ):
            with mock.patch.object(_render, "console") as console:
                _render._print_webhook(_wire(auth=auth, headers={"X-Team": "***", "X-Env": "***"}), "Webhook wh1")
            shown = dict(console.table.call_args.args[0])
            self.assertEqual((shown["auth"], shown["headers"]), (expected, "X-Team, X-Env"))
        self.assertEqual(_render._host("https://hooks.example.com/***"), "hooks.example.com")

    def _delete(self, *, yes: bool, tty: bool) -> mock.Mock:
        api = mock.Mock()
        api.webhook.get.return_value = _wire()
        stdin = mock.Mock()
        stdin.isatty.return_value = tty
        with (
            mock.patch.object(_crud, "app_ctx", return_value=mock.Mock(api=api)),
            mock.patch.object(_crud.sys, "stdin", stdin),
            mock.patch.object(_crud, "console"),
            contextlib.suppress(typer.Exit),
        ):
            _crud.delete.__wrapped__("wh1", yes=yes)
        return api

    def test_a_delete_refused_while_in_use_says_why_and_where_to_list_them(self) -> None:
        api = mock.Mock()
        api.webhook.get.return_value = _wire()
        detail = "Used in 7 watches (Hiring watch (2 steps); … and 2 more). Point the steps that send to it at another webhook or a URL of their own first."
        api.webhook.delete.side_effect = ApiError(
            409,
            {
                "error": "webhook_in_use",
                "detail": detail,
                "watch_count": 7,
                "watches": [{"watch_id": "w1", "watch_name": "Hiring watch", "step_count": 2}],
                "next_cursor": "w1",
            },
        )
        with (
            mock.patch.object(_crud, "app_ctx", return_value=mock.Mock(api=api)),
            mock.patch.object(_crud, "console") as console,
            self.assertRaises(typer.Exit),
        ):
            _crud.delete.__wrapped__("wh1", yes=True)
        console.error.assert_called_once_with(detail)
        console.hint.assert_called_once_with("List them: magpie watch list --webhook wh1")

    def test_delete_asks_first_and_never_deletes_piped_without_yes(self) -> None:
        self._delete(yes=True, tty=False).webhook.delete.assert_called_once_with("wh1")
        self._delete(yes=False, tty=False).webhook.delete.assert_not_called()


class ActionGetNamesItsSavedWebhookTests(unittest.TestCase):
    def test_a_step_sending_to_a_saved_webhook_shows_its_name(self) -> None:
        api = mock.Mock()
        api.watch.get_action.return_value = build_watch_action_wire(
            id="act1",
            kind="webhook",
            rank=1,
            config={"webhook_id": "wh1", "delivery": "instant", "fields": {}},
            webhook_name="Hiring alerts",
        )
        with (
            mock.patch.object(_actions, "app_ctx", return_value=mock.Mock(api=api)),
            mock.patch.object(_actions, "_print_detail") as detail,
            mock.patch.object(_actions, "console"),
        ):
            _actions.action_get.__wrapped__("act1", jsonl=False, output=None)
        self.assertIn(("sends to", "Hiring alerts (wh1)"), detail.call_args.args[1])


class WebhookTestTests(unittest.TestCase):
    def _run(self, result: WebhookTestResponse) -> tuple[mock.Mock, mock.Mock]:
        api = mock.Mock()
        api.webhook.get.return_value = _wire()
        api.webhook.test.return_value = result
        with (
            mock.patch.object(_send_test, "app_ctx", return_value=mock.Mock(api=api)),
            mock.patch.object(_send_test, "console") as console,
        ):
            with contextlib.suppress(typer.Exit):
                _send_test.test.__wrapped__("wh1")
        return api, console

    def test_says_what_came_back_in_one_line(self) -> None:
        api, console = self._run(WebhookTestResponse(ok=True, http_status=200, duration_ms=140))
        self.assertEqual(api.webhook.test.call_args.args[0]["webhook_id"], "wh1")
        console.success.assert_called_once_with("Test sent to Hiring alerts | HTTP 200 | 140 ms")
        _, console = self._run(WebhookTestResponse(ok=False, http_status=401, duration_ms=90))
        console.error.assert_called_once_with("Test failed for Hiring alerts | HTTP 401 | 90 ms")
        _, console = self._run(WebhookTestResponse(ok=False, error="Couldn't reach it.", duration_ms=3000))
        console.error.assert_called_once_with("Test failed for Hiring alerts | Couldn't reach it. | 3000 ms")


if __name__ == "__main__":
    unittest.main()
