"""`magpie connection` flows: a bad address is said as such before any key
is read (create and edit); an edit with nothing
to change, or of a connection holding a setting this version doesn't know,
is refused before anything is read; a failed check says the edit that fixes
it; the 409 fix command for odd refusals; and the typer wiring itself, run
through the real command line. Stdlib `unittest`; run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from datetime import UTC, datetime
from typing import Any
from unittest import mock

import typer
from test_connection import SERVER, _mutation, _wire
from typer.testing import CliRunner, Result

from openmagpie.cli import app
from openmagpie.commands import llm
from openmagpie.commands._shared import secrets as _secrets
from openmagpie.commands._shared.connections import connection_fix
from openmagpie.commands._shared.upgrade import UPGRADE_HINT
from openmagpie.commands.connection import _check, _crud, _delete, _kinds
from openmagpie.commands.watch import _bower
from openmagpie.http.errors import ApiError
from openmagpie_schema.connection_checks import ConnectionCheckResponse
from openmagpie_schema.connection_status import ConnectionStatusResponse
from openmagpie_schema.connections import (
    ConnectionKind,
    ConnectionListResponse,
    ConnectionWire,
)
from openmagpie_schema.engine import EngineListResponse, EngineStatus


class _Base(unittest.TestCase):
    def _api(self) -> mock.Mock:
        api = mock.Mock()
        api.create.side_effect = lambda body, dry_run=False: _mutation(body, dry_run)
        api.update.side_effect = lambda cid, body, dry_run=False: _mutation({**body, "id": cid}, dry_run)
        api.get.return_value = _wire()
        api.list.return_value = ConnectionListResponse(items=[])  # none of the kind yet
        return api

    def _patch(self, target: object, name: str, **kwargs: Any) -> mock.Mock:
        patcher = mock.patch.object(target, name, **kwargs)
        started = patcher.start()
        self.addCleanup(patcher.stop)
        return started

    def _ctx(self, module: object, api: mock.Mock) -> None:
        self._patch(module, "app_ctx").return_value.api.connection = api
        self._patch(module, "console")


class AddressFirstTests(_Base):
    def test_create_says_a_bad_address_before_asking_for_the_key(self) -> None:
        api = self._api()
        self._ctx(_crud, api)
        read = self._patch(_crud, "_read_secret_from")
        refused = self._patch(_crud, "_abort_union_validation_error", side_effect=typer.Exit(1))
        with self.assertRaises(typer.Exit):
            _crud.create.__wrapped__(ConnectionKind.OPENBOWER, url="openbower.example.com", dry_run=False, yes=True)
        # FAILS if the key is asked for before the address is checked.
        read.assert_not_called()
        self.assertIn("server_url", str(refused.call_args.args[0]))
        api.create.assert_not_called()

    def test_a_kind_already_connected_is_said_before_the_key_is_read(self) -> None:
        api = self._api()
        api.list.return_value = ConnectionListResponse(items=[_wire()])
        self._ctx(_crud, api)
        read = self._patch(_crud, "_read_secret_from")
        abort = self._patch(_crud, "_abort", side_effect=typer.Exit(1))
        with self.assertRaises(typer.Exit):
            _crud.create.__wrapped__(ConnectionKind.OPENBOWER, url=SERVER, dry_run=False, yes=True)
        # FAILS (the key asked for, then a server "Validation error") if not looked for first.
        read.assert_not_called()
        api.create.assert_not_called()
        self.assertIn("already connected (c1)", abort.call_args.args[0])
        self.assertIn("magpie connection edit c1 --url <address> --key", abort.call_args.args[0])

    def test_edit_says_a_bad_address_not_add_key(self) -> None:
        api = self._api()
        self._ctx(_crud, api)
        read = self._patch(_crud, "_read_secret_from")
        abort = self._patch(_crud, "_abort", side_effect=typer.Exit(1))
        refused = self._patch(_crud, "_abort_union_validation_error", side_effect=typer.Exit(1))
        with self.assertRaises(typer.Exit):
            _crud.edit.__wrapped__("c1", url="https://h:99999", key=False, dry_run=False, yes=True)
        # FAILS (told to add --key for "another server") if the address isn't checked before that guard.
        abort.assert_not_called()
        read.assert_not_called()
        self.assertIn("out-of-range port", str(refused.call_args.args[0]))


class EditRefusalTests(_Base):
    def test_a_setting_this_version_doesnt_know_is_refused_with_the_upgrade_hint(self) -> None:
        api = self._api()
        api.get.return_value = _wire(settings={"server_url": SERVER, "api_key": "***", "timeout": 5})
        self._ctx(_crud, api)
        read = self._patch(_crud, "_read_secret_from")
        console = self._patch(_kinds, "console")
        with self.assertRaises(typer.Exit):
            _crud.edit.__wrapped__("c1", url=None, key=True, dry_run=False, yes=True)
        # FAILS ("Extra inputs are not permitted") if the newer setting reaches validation.
        self.assertIn("timeout", console.error.call_args.args[0])
        console.hint.assert_called_with(UPGRADE_HINT)
        read.assert_not_called()

    def test_edit_and_delete_piped_without_yes_are_refused(self) -> None:
        api = self._api()
        self._ctx(_crud, api)
        self._ctx(_delete, api)
        stdin = mock.Mock()
        stdin.isatty.return_value = False
        self._patch(_crud.sys, "stdin", new=stdin)
        with self.assertRaises(typer.Exit):
            _crud.edit.__wrapped__("c1", url=None, key=True, dry_run=False, yes=False)
        api.get.assert_not_called()
        with self.assertRaises(typer.Exit):
            _delete.delete.__wrapped__("c1", yes=False)
        api.delete.assert_not_called()


class CheckHintTests(_Base):
    def _check(self, answer: ConnectionCheckResponse) -> mock.Mock:
        api = self._api()
        api.check_now.side_effect = ApiError(404, "<html>Not Found</html>")  # an older server
        api.check.return_value = answer
        self._patch(_check, "app_ctx").return_value.api.connection = api
        console = self._patch(_check, "console")
        with self.assertRaises(typer.Exit):
            _check.check.__wrapped__("c1")
        return console

    def test_a_failed_check_hints_the_edit_that_fixes_it(self) -> None:
        for field, hint in (("api_key", "edit c1 --key"), ("server_url", "edit c1 --url <address> --key")):
            with self.subTest(field=field):
                console = self._check(ConnectionCheckResponse(ok=False, error="nope", field=field))
                self.assertIn(hint, console.hint.call_args.args[0])

    def test_no_error_text_isnt_printed_as_none(self) -> None:
        console = self._check(ConnectionCheckResponse(ok=False))
        self.assertNotIn("None", console.error.call_args.args[0])


class ConnectionFixTests(unittest.TestCase):
    def _fix(self, **overrides: object) -> str | None:
        body = {
            "error": "connection_reconnect",
            "kind": "openbower",
            "connection_id": "c1",
            "fields": [],
            "detail": "x",
        }
        return connection_fix({**body, **overrides})

    def test_odd_refusals_still_get_a_working_command(self) -> None:
        # An address alone still takes the key (never sent somewhere new); none named asks for both.
        self.assertEqual(
            self._fix(fields=["server_url"]), "Enter it again: `magpie connection edit c1 --url <address> --key`."
        )
        self.assertEqual(self._fix(fields=[]), "Enter it again: `magpie connection edit c1 --url <address> --key`.")

    def test_a_problem_this_version_doesnt_know_says_to_upgrade(self) -> None:
        self.assertEqual(self._fix(error="connection_expired"), UPGRADE_HINT)


class ConnectBowerCopyTests(unittest.TestCase):
    def test_every_hint_names_a_command_that_runs_as_typed(self) -> None:
        self.assertIn("magpie connection create --kind openbower --url <address>", _bower._API_URL_GONE)
        with self.assertRaises(typer.BadParameter) as refused:
            _bower.connect_bower.__wrapped__(
                "w1",
                webhook_url=False,
                new=False,
                api_url="",
                name="",
                label="",
                fields="",
                digest=None,
                rank=None,
                file=None,
                template=False,
                output=None,
                action="",
                dry_run=False,
                yes=True,
            )
        # FAILS ("Missing option '--url'" when typed) if the hint drops --url.
        self.assertIn("--kind openbower --url <address>", str(refused.exception))


class WiringTests(unittest.TestCase):
    """The real command line: typer parses each flag as declared."""

    def _invoke(self, *args: str, api: mock.Mock, noun: str = "connection") -> Result:
        with (
            mock.patch.object(_crud, "app_ctx") as crud_ctx,
            mock.patch.object(_check, "app_ctx") as check_ctx,
            mock.patch.object(llm, "app_ctx") as llm_ctx,
            mock.patch.object(_crud, "_read_secret_from", return_value="obw_k"),
        ):
            crud_ctx.return_value.api.connection = api
            check_ctx.return_value.api.connection = api
            llm_ctx.return_value.api.engine = api
            return CliRunner().invoke(app, [noun, *args])

    def test_the_llm_flags_parse_as_declared(self) -> None:
        api = mock.Mock()
        api.create.side_effect = lambda body, dry_run=False: _mutation(body, dry_run)
        api.update.side_effect = lambda cid, body, dry_run=False: _mutation({**body, "id": cid}, dry_run)
        settings = {"api": "openai_compat", "base_url": "http://ollama.test/v1", "api_key": "", "default_model": "m"}
        api.get.return_value = ConnectionWire.model_validate(
            {"id": "c3", "kind": "llm", "name": "ollama", "is_default": False, "settings": settings, "user_id": "u"}
        )
        url = "http://ollama.test/v1"
        create = ["create", "--kind", "llm", "--url", url, "--model", "m", "--reasoning", "low", "--default"]
        result = self._invoke(*create, "--key", "--name", "home", "--dry-run", api=api)
        self.assertEqual(result.exit_code, 0, result.output)
        body = api.create.call_args.args[0]
        self.assertEqual(
            (body["settings"]["reasoning_effort"], body["is_default"], body["name"]), ("low", True, "home")
        )
        result = self._invoke("edit", "c3", "--model", "m2", "--no-reasoning", "--dry-run", api=api)
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(api.update.call_args.args[1]["settings"]["default_model"], "m2")
        # A reasoning effort the schema doesn't have is a usage error.
        self.assertEqual(self._invoke(*create[:-3], "--reasoning", "lots", api=api).exit_code, 2)

    def test_llm_list_is_mounted(self) -> None:
        api = mock.Mock()
        api.list.return_value = EngineListResponse(
            items=[
                EngineStatus(kind="openai_compat", connection_id="c3", name="ollama", default_model="m", available=True)
            ],
            default_kind="openai_compat",
            default_connection_id="c3",
        )
        result = self._invoke("list", "--jsonl", api=api, noun="llm")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn('"is_default_model":true', result.output)

    def test_the_flags_parse_as_declared(self) -> None:
        api = mock.Mock()
        api.create.side_effect = lambda body, dry_run=False: _mutation(body, dry_run)
        api.update.side_effect = lambda cid, body, dry_run=False: _mutation({**body, "id": cid}, dry_run)
        api.get.return_value = _wire()
        api.list.return_value = ConnectionListResponse(items=[])  # create: none of the kind yet
        api.check_now.return_value = ConnectionStatusResponse(available=True, checked_at=datetime.now(UTC))
        runs = {
            "create": ["create", "--kind", "openbower", "--url", SERVER, "--dry-run"],
            "edit": ["edit", "c1", "--key", "--dry-run"],
            "list": ["list", "--kind", "openbower", "--jsonl"],
            "check": ["check", "c1"],
        }
        for name, args in runs.items():
            with self.subTest(name):
                result = self._invoke(*args, api=api)
                self.assertEqual(result.exit_code, 0, result.output)
            api.list.return_value = ConnectionListResponse(items=[_wire()])
        self.assertEqual(api.create.call_args.args[0]["settings"]["api_key"], "obw_k")
        self.assertEqual(api.list.call_args.kwargs["kind"], ConnectionKind.OPENBOWER)
        # --kind is required.
        self.assertEqual(self._invoke("create", "--url", SERVER, api=api).exit_code, 2)


if __name__ == "__main__":
    unittest.main()


class SharedReadTests(unittest.TestCase):
    def test_a_409_that_isnt_a_connection_problem_gets_no_connection_fix(self) -> None:
        # Another refusal carrying error, kind and detail (a newer one): not read as "upgrade magpie".
        body = {"error": "kind_immutable", "kind": "webhook", "detail": "x", "fields": []}
        self.assertIsNone(connection_fix(body))

    def test_an_empty_hidden_prompt_says_nothing_was_entered(self) -> None:
        stdin = mock.Mock()
        stdin.isatty.return_value = True
        with (
            mock.patch.object(_secrets.sys, "stdin", new=stdin),
            mock.patch.object(_secrets, "_read_secret", return_value=""),
            mock.patch.object(_secrets, "console") as console,
            mock.patch.dict(_secrets.os.environ, {}, clear=True),
            self.assertRaises(typer.Exit),
        ):
            _secrets._read_secret_from("OPENBOWER_API_KEY", "OpenBower API key")
        # FAILS ("...or run interactively", to someone at a terminal) if the TTY case isn't its own.
        self.assertEqual(console.error.call_args.args[0], "No OpenBower API key entered.")
