"""`magpie openbower signal`: a webhook URL is read from piped stdin or a
hidden prompt (never argv); import and edit check the body here, preview
(the server reads the columns), confirm, then apply; piped without --yes is
refused before anything; an edit without --webhook-url leaves the URL out,
so the saved one stays. Stdlib `unittest`; run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

import typer

from openmagpie import routes
from openmagpie.commands._shared import in_use
from openmagpie.commands.openbower import _signal
from openmagpie.http import ApiError
from openmagpie_schema.openbower import OpenBowerSignalMutationResponse, OpenBowerSignalWire

URL = "https://api.openbower.example.com/v1/signals/01SIGNAL/ingest/tok_secret"
SHOWN = "https://api.openbower.example.com/***"
COLUMNS = [{"key": "c_company", "label": "Company", "type": "text"}]


def _wire(**fields: Any) -> OpenBowerSignalWire:
    return OpenBowerSignalWire.model_validate(
        {
            "id": "s1",
            "name": "Hiring leads",
            "external_id": "01SIGNAL",
            "webhook_url": SHOWN,
            "columns": COLUMNS,
            "user_id": "u1",
            **fields,
        }
    )


def _mutation(body: dict[str, Any], dry_run: bool, *, signal_id: str | None) -> OpenBowerSignalMutationResponse:
    return OpenBowerSignalMutationResponse.model_validate(
        {
            "id": signal_id or (None if dry_run else "s1"),
            "name": body.get("name", "Hiring leads"),
            "external_id": "01SIGNAL",
            "webhook_url": SHOWN,
            "columns": COLUMNS,
            "user_id": "u1",
            "dry_run": dry_run,
        }
    )


def _stdin(*, tty: bool) -> mock.Mock:
    stdin = mock.Mock()
    stdin.isatty.return_value = tty
    return stdin


class SignalCommandCase(unittest.TestCase):
    """The commands with the API, the console and the renderer faked. No
    tests of its own, so a subclass in another file runs only its own."""

    def setUp(self) -> None:
        self.api = mock.Mock()
        self.api.import_signal.side_effect = lambda body, dry_run=False: _mutation(body, dry_run, signal_id=None)
        self.api.create.side_effect = lambda body, dry_run=False: _mutation(body, dry_run, signal_id=None)
        self.api.update.side_effect = lambda sid, body, dry_run=False: _mutation(body, dry_run, signal_id=sid)
        self.api.get.return_value = _wire()
        ctx = mock.patch.object(_signal, "app_ctx")
        self.addCleanup(ctx.stop)
        ctx.start().return_value.api.openbower_signal = self.api
        console = mock.patch.object(_signal, "console")
        self.addCleanup(console.stop)
        self.console = console.start()
        printed = mock.patch.object(_signal, "_print_signal")
        self.addCleanup(printed.stop)
        printed.start()


class SignalCommandTests(SignalCommandCase):
    def test_import_reads_the_url_then_previews_and_imports(self) -> None:
        with mock.patch.object(_signal, "_read_secret_from", return_value=URL) as read:
            _signal.import_.__wrapped__(name="Hiring leads", dry_run=False, yes=True)
        read.assert_called_once_with(None, "Webhook URL")
        self.assertEqual([c.kwargs["dry_run"] for c in self.api.import_signal.call_args_list], [True, False])
        self.assertEqual(self.api.import_signal.call_args.args[0], {"name": "Hiring leads", "webhook_url": URL})

    def test_without_name_it_asks_for_the_url_then_the_name(self) -> None:
        with (
            mock.patch.object(_signal, "_read_secret_from", return_value=URL) as read,
            mock.patch.object(_signal.sys, "stdin", _stdin(tty=True)),
            mock.patch.object(_signal.typer, "prompt", return_value="Hiring leads") as prompt,
        ):
            _signal.import_.__wrapped__(name=None, dry_run=True, yes=False)
        read.assert_called_once()
        prompt.assert_called_once_with("Name", default=None)
        self.assertEqual(self.api.import_signal.call_args.args[0], {"name": "Hiring leads", "webhook_url": URL})

    def test_piped_without_name_is_refused_before_the_url_is_read(self) -> None:
        with (
            mock.patch.object(_signal, "_read_secret_from") as read,
            mock.patch.object(_signal.sys, "stdin", _stdin(tty=False)),
            mock.patch.object(_signal, "_abort", side_effect=typer.Exit(1)) as abort,
            self.assertRaises(typer.Exit),
        ):
            _signal.import_.__wrapped__(name=None, dry_run=False, yes=True)
        # FAILS (the piped URL read, then a prompt with no terminal) if not refused first.
        read.assert_not_called()
        self.assertIn("--name", abort.call_args.args[0])

    def test_ctrl_c_at_the_name_prompt_exits_130_as_the_hidden_one_does(self) -> None:
        with (
            mock.patch.object(_signal, "_read_secret_from", return_value=URL),
            mock.patch.object(_signal.sys, "stdin", _stdin(tty=True)),
            mock.patch.object(_signal.typer, "prompt", side_effect=typer.Abort()),
            self.assertRaises(typer.Exit) as exited,
        ):
            _signal.import_.__wrapped__(name=None, dry_run=False, yes=True)
        # FAILS (typer's "Aborted!" and exit 1) without the shared prompt.
        self.assertEqual(exited.exception.exit_code, 130)

    def test_a_bad_name_is_refused_before_the_url_is_read(self) -> None:
        with (
            mock.patch.object(_signal, "_read_secret_from") as read,
            mock.patch.object(_signal, "_abort_union_validation_error", side_effect=typer.Exit(1)),
            self.assertRaises(typer.Exit),
        ):
            _signal.import_.__wrapped__(name="  ", dry_run=False, yes=True)
        read.assert_not_called()

    def test_a_url_of_the_wrong_shape_is_refused_before_the_name_is_asked(self) -> None:
        with (
            mock.patch.object(_signal, "_read_secret_from", return_value="ftp://example.com/x"),
            mock.patch.object(_signal.sys, "stdin", _stdin(tty=True)),
            mock.patch.object(_signal.typer, "prompt") as prompt,
            mock.patch.object(_signal, "_abort_union_validation_error", side_effect=typer.Exit(1)),
            self.assertRaises(typer.Exit),
        ):
            _signal.import_.__wrapped__(name=None, dry_run=False, yes=True)
        prompt.assert_not_called()

    def test_an_import_dry_run_stops_after_the_preview(self) -> None:
        with mock.patch.object(_signal, "_read_secret_from", return_value=URL):
            _signal.import_.__wrapped__(name="Hiring leads", dry_run=True, yes=False)
        self.assertEqual(self.api.import_signal.call_count, 1)

    def test_piped_without_yes_is_refused_before_the_url_or_any_call(self) -> None:
        with (
            mock.patch.object(_signal, "_read_secret_from") as read,
            mock.patch.object(_signal.sys, "stdin", _stdin(tty=False)),
            self.assertRaises(typer.Exit),
        ):
            _signal.import_.__wrapped__(name="Hiring leads", dry_run=False, yes=False)
        # FAILS if the URL is read and OpenBower asked before refusing.
        read.assert_not_called()
        self.api.import_signal.assert_not_called()

    def test_a_rename_sends_only_the_name(self) -> None:
        with mock.patch.object(_signal, "_read_secret_from") as read:
            _signal.edit.__wrapped__("s1", name="Pipeline", webhook_url=False, dry_run=False, yes=True)
        read.assert_not_called()
        self.assertEqual(self.api.update.call_args.args[1], {"name": "Pipeline"})

    def test_webhook_url_reads_the_new_one_and_keeps_the_name(self) -> None:
        rotated = URL.replace("tok_secret", "tok_rotated")
        with mock.patch.object(_signal, "_read_secret_from", return_value=rotated):
            _signal.edit.__wrapped__("s1", name=None, webhook_url=True, dry_run=False, yes=True)
        self.assertEqual(self.api.update.call_args.args[1], {"webhook_url": rotated})

    def test_a_bare_edit_asks_for_the_url_then_the_name_enter_keeping_each(self) -> None:
        with (
            mock.patch.object(_signal.sys, "stdin", _stdin(tty=True)),
            mock.patch.object(_signal, "_read_secret", return_value="") as url,
            mock.patch.object(_signal.typer, "prompt", return_value="Pipeline") as name,
        ):
            _signal.edit.__wrapped__("s1", name=None, webhook_url=False, dry_run=False, yes=True)
        url.assert_called_once()
        self.assertEqual(name.call_args.kwargs["default"], "Hiring leads")
        # Enter kept the URL: it isn't sent, so the saved one stays.
        self.assertEqual(self.api.update.call_args.args[1], {"name": "Pipeline"})

    def test_a_bare_edit_refuses_a_url_of_the_wrong_shape_before_asking_the_name(self) -> None:
        with (
            mock.patch.object(_signal.sys, "stdin", _stdin(tty=True)),
            mock.patch.object(_signal, "_read_secret", return_value="ftp://example.com/x"),
            mock.patch.object(_signal.typer, "prompt") as name,
            mock.patch.object(_signal, "_abort_union_validation_error", side_effect=typer.Exit(1)),
            self.assertRaises(typer.Exit),
        ):
            _signal.edit.__wrapped__("s1", name=None, webhook_url=False, dry_run=False, yes=True)
        # FAILS (the name asked first, the URL refused only at the end) if checked late.
        name.assert_not_called()
        self.api.update.assert_not_called()

    def test_an_edit_refuses_a_blank_name_before_the_url_is_read(self) -> None:
        with (
            mock.patch.object(_signal.sys, "stdin", _stdin(tty=True)),
            mock.patch.object(_signal, "_read_secret_from") as read,
            mock.patch.object(_signal, "_abort_union_validation_error", side_effect=typer.Exit(1)),
            self.assertRaises(typer.Exit),
        ):
            _signal.edit.__wrapped__("s1", name="  ", webhook_url=True, dry_run=False, yes=True)
        read.assert_not_called()

    def test_a_bare_edit_sends_a_typed_url_and_keeps_the_name(self) -> None:
        rotated = URL.replace("tok_secret", "tok_rotated")
        with (
            mock.patch.object(_signal.sys, "stdin", _stdin(tty=True)),
            mock.patch.object(_signal, "_read_secret", return_value=rotated),
            mock.patch.object(_signal.typer, "prompt", return_value="Hiring leads"),
        ):
            _signal.edit.__wrapped__("s1", name=None, webhook_url=False, dry_run=False, yes=True)
        self.assertEqual(self.api.update.call_args.args[1], {"webhook_url": rotated})

    def test_an_empty_name_is_refused_not_kept(self) -> None:
        with (
            mock.patch.object(_signal, "_abort_union_validation_error", side_effect=typer.Exit(1)),
            self.assertRaises(typer.Exit),
        ):
            _signal.edit.__wrapped__("s1", name="  ", webhook_url=False, dry_run=False, yes=True)
        self.api.update.assert_not_called()

    def test_a_bare_edit_that_keeps_both_asks_openbower_nothing(self) -> None:
        with (
            mock.patch.object(_signal.sys, "stdin", _stdin(tty=True)),
            mock.patch.object(_signal, "_read_secret", return_value=""),
            mock.patch.object(_signal.typer, "prompt", return_value="Hiring leads"),
        ):
            _signal.edit.__wrapped__("s1", name=None, webhook_url=False, dry_run=False, yes=True)
        self.api.update.assert_not_called()
        self.assertEqual(self.console.warn.call_args.args[0], "Nothing changed.")

    def test_a_bare_edit_piped_is_refused_before_anything(self) -> None:
        with (
            mock.patch.object(_signal.sys, "stdin", _stdin(tty=False)),
            mock.patch.object(_signal, "_abort", side_effect=typer.Exit(1)) as abort,
            self.assertRaises(typer.Exit),
        ):
            _signal.edit.__wrapped__("s1", name=None, webhook_url=False, dry_run=False, yes=True)
        self.assertIn("--name or --webhook-url", abort.call_args.args[0])
        self.api.get.assert_not_called()

    def test_a_url_the_server_would_refuse_by_its_shape_is_said_before_any_call(self) -> None:
        with (
            mock.patch.object(_signal, "_read_secret_from", return_value="ftp://example.com/x"),
            mock.patch.object(_signal, "_abort_union_validation_error", side_effect=typer.Exit(1)),
            self.assertRaises(typer.Exit),
        ):
            _signal.import_.__wrapped__(name="Hiring leads", dry_run=False, yes=True)
        self.api.import_signal.assert_not_called()

    def test_a_delete_refused_while_in_use_says_why_and_where_to_list_them(self) -> None:
        detail = "Used in 1 watch (Hiring watch). Point the steps that send to it at another signal or a URL of their own first."
        refusal = {
            "error": "openbower_signal_in_use",
            "detail": detail,
            "watch_count": 1,
            "watches": [],
            "next_cursor": None,
        }
        self.api.delete.side_effect = ApiError(409, refusal)
        with mock.patch.object(in_use, "console", new=self.console), self.assertRaises(typer.Exit):
            _signal.delete.__wrapped__("s1", yes=True)
        self.console.error.assert_called_once_with(detail)
        self.console.hint.assert_called_once_with("List them: magpie watch list --signal s1")
        self.console.success.assert_not_called()
        # Any other refusal is the shared handler's, not this one: uncoded, or
        # coded as something else.
        for other in ({"detail": "changed"}, {"error": "webhook_in_use", "detail": "Used in 1 watch."}):
            self.api.delete.side_effect = ApiError(409, other)
            with self.subTest(body=other), self.assertRaises(ApiError):
                _signal.delete.__wrapped__("s1", yes=True)

    def test_delete_says_it_stays_in_openbower(self) -> None:
        with (
            mock.patch.object(_signal, "typer") as typer_mod,
            mock.patch.object(_signal.sys, "stdin", _stdin(tty=True)),
        ):
            typer_mod.confirm.return_value = True
            _signal.delete.__wrapped__("s1", yes=False)
        self.assertIn("It stays in OpenBower", self.console.warn.call_args.args[0])
        self.api.delete.assert_called_once_with("s1")


class SignalRoutesTests(unittest.TestCase):
    def test_the_routes_are_the_server_s(self) -> None:
        self.assertEqual(routes.openbower_signals.collection, "/v1/openbower/signals")
        self.assertEqual(routes.openbower_signals.import_, "/v1/openbower/signals/import")
        self.assertEqual(routes.openbower_signals.detail("s1"), "/v1/openbower/signals/s1")
        self.assertEqual(routes.openbower_signals.refresh("s1"), "/v1/openbower/signals/s1/refresh")
