"""`magpie connection`: a key is read from piped stdin, the kind's env var
(said) or a hidden prompt (never argv); create and edit check the settings
here, preview (the server checks them), confirm, then apply; piped without
--yes is refused before anything; an edit without --key sends it masked, so
the saved one stays, and is refused for another server; `check` is one line. Stdlib `unittest`; run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

import typer

from openmagpie.commands._shared import secrets
from openmagpie.commands.connection import _check, _crud
from openmagpie.http.errors import ApiError
from openmagpie_schema.connection_checks import ConnectionCheckResponse
from openmagpie_schema.connections import (
    ConnectionKind,
    ConnectionListResponse,
    ConnectionMutationResponse,
    ConnectionWire,
)

SERVER = "https://openbower.example.com"


def _wire(**fields: Any) -> ConnectionWire:
    return ConnectionWire.model_validate(
        {
            "id": "c1",
            "kind": "openbower",
            "settings": {"server_url": SERVER, "api_key": "***"},
            "user_id": "u1",
            **fields,
        }
    )


def _mutation(body: dict[str, Any], dry_run: bool) -> ConnectionMutationResponse:
    settings = {**body["settings"], "api_key": "***"}
    return ConnectionMutationResponse(
        id=None if dry_run and "id" not in body else "c1",
        kind=ConnectionKind.OPENBOWER,
        settings=settings,
        user_id="u1",
        dry_run=dry_run,
    )


def _stdin(*, tty: bool, line: str = "") -> mock.Mock:
    stdin = mock.Mock()
    stdin.isatty.return_value = tty
    stdin.readline.return_value = line
    return stdin


class ReadSecretFromTests(unittest.TestCase):
    def _read(self) -> str:
        return secrets._read_secret_from("OPENBOWER_API_KEY", "OpenBower API key")

    def test_a_piped_key_beats_the_env_var(self) -> None:
        # FAILS if a stale env var silently wins over the key piped for this command.
        with (
            mock.patch.dict("os.environ", {"OPENBOWER_API_KEY": "obw_stale"}),
            mock.patch.object(secrets.sys, "stdin", _stdin(tty=False, line="obw_piped\n")),
        ):
            self.assertEqual(self._read(), "obw_piped")

    def test_the_env_var_is_said_when_its_used(self) -> None:
        with (
            mock.patch.dict("os.environ", {"OPENBOWER_API_KEY": " obw_env "}),
            mock.patch.object(secrets.sys, "stdin", _stdin(tty=True)),
            mock.patch.object(secrets.getpass, "getpass", side_effect=AssertionError("prompted")),
            mock.patch.object(secrets, "console") as console,
        ):
            self.assertEqual(self._read(), "obw_env")
        self.assertIn("$OPENBOWER_API_KEY", console.hint.call_args.args[0])

    def test_piped_stdin_gives_its_first_line(self) -> None:
        with (
            mock.patch.dict("os.environ", {}, clear=True),
            mock.patch.object(secrets.sys, "stdin", _stdin(tty=False, line="obw_piped\n")),
        ):
            self.assertEqual(self._read(), "obw_piped")

    def test_a_terminal_gets_a_hidden_prompt_and_ctrl_c_exits_130(self) -> None:
        with (
            mock.patch.dict("os.environ", {}, clear=True),
            mock.patch.object(secrets.sys, "stdin", _stdin(tty=True)),
            mock.patch.object(secrets.getpass, "getpass", return_value="obw_typed"),
        ):
            self.assertEqual(self._read(), "obw_typed")
        with (
            mock.patch.dict("os.environ", {}, clear=True),
            mock.patch.object(secrets.sys, "stdin", _stdin(tty=True)),
            mock.patch.object(secrets.getpass, "getpass", side_effect=KeyboardInterrupt),
            self.assertRaises(typer.Exit) as raised,
        ):
            self._read()
        self.assertEqual(raised.exception.exit_code, 130)

    def test_nothing_given_exits_1_naming_where_it_comes_from(self) -> None:
        with (
            mock.patch.dict("os.environ", {}, clear=True),
            mock.patch.object(secrets.sys, "stdin", _stdin(tty=False, line="\n")),
            mock.patch.object(secrets, "console") as console,
            self.assertRaises(typer.Exit),
        ):
            self._read()
        self.assertIn("OPENBOWER_API_KEY", console.error.call_args.args[0])


class ConnectionCrudTests(unittest.TestCase):
    def _api(self) -> mock.Mock:
        api = mock.Mock()
        api.create.side_effect = lambda body, dry_run=False: _mutation(body, dry_run)
        api.update.side_effect = lambda cid, body, dry_run=False: _mutation({**body, "id": cid}, dry_run)
        api.get.return_value = _wire()
        api.list.return_value = ConnectionListResponse(items=[])  # none of the kind yet
        return api

    def _ctx(self, api: mock.Mock):
        ctx = mock.patch.object(_crud, "app_ctx")
        started = ctx.start()
        self.addCleanup(ctx.stop)
        started.return_value.api.connection = api
        console = mock.patch.object(_crud, "console")
        console.start()
        self.addCleanup(console.stop)

    def test_create_reads_the_key_then_previews_and_creates(self) -> None:
        api = self._api()
        self._ctx(api)
        with mock.patch.object(_crud, "_read_secret_from", return_value="obw_key") as read:
            _crud.create.__wrapped__(ConnectionKind.OPENBOWER, url=SERVER, dry_run=False, yes=True)
        read.assert_called_once_with("OPENBOWER_API_KEY", "OpenBower API key")
        self.assertEqual([c.kwargs["dry_run"] for c in api.create.call_args_list], [True, False])
        body = api.create.call_args.args[0]
        expected = {"server_url": SERVER, "api_key": "obw_key"}
        self.assertEqual(body, {"kind": "openbower", "settings": expected, "name": None, "is_default": None})

    def test_create_dry_run_stops_after_the_checked_preview(self) -> None:
        api = self._api()
        self._ctx(api)
        with mock.patch.object(_crud, "_read_secret_from", return_value="obw_key"):
            _crud.create.__wrapped__(ConnectionKind.OPENBOWER, url=SERVER, dry_run=True, yes=True)
        self.assertEqual(api.create.call_count, 1)

    def test_an_edit_without_key_sends_it_masked_so_the_saved_one_stays(self) -> None:
        api = self._api()
        self._ctx(api)
        with mock.patch.object(_crud, "_read_secret_from") as read:
            _crud.edit.__wrapped__("c1", url=f"{SERVER}:443/bower", key=False, dry_run=False, yes=True)
        read.assert_not_called()
        body = api.update.call_args.args[1]
        self.assertEqual(body["settings"], {"server_url": f"{SERVER}:443/bower", "api_key": "***"})

    def test_another_server_without_key_is_refused_before_any_call(self) -> None:
        api = self._api()
        self._ctx(api)
        with mock.patch.object(_crud, "_abort", side_effect=typer.Exit(1)) as abort, self.assertRaises(typer.Exit):
            _crud.edit.__wrapped__("c1", url="https://new.example.com", key=False, dry_run=False, yes=True)
        # FAILS (the server refusing in its own terms after two calls) if not refused here.
        self.assertIn("Add --key", abort.call_args.args[0])
        api.update.assert_not_called()

    def _ask(self, *, address: str, key: str):
        return (
            mock.patch.object(_crud.sys, "stdin", _stdin(tty=True)),
            mock.patch.object(_crud.typer, "prompt", return_value=address),
            mock.patch.object(_crud, "_read_secret", return_value=key),
        )

    def test_a_bare_edit_asks_for_the_address_then_the_key_enter_keeping_it(self) -> None:
        api = self._api()
        self._ctx(api)
        stdin, prompt, secret = self._ask(address=f"{SERVER}/bower", key="")
        with stdin, prompt as asked, secret:
            _crud.edit.__wrapped__("c1", url=None, key=False, dry_run=False, yes=True)
        self.assertEqual(asked.call_args.kwargs["default"], SERVER)
        # Enter kept the key: it goes back masked, so the saved one stays.
        self.assertEqual(api.update.call_args.args[1]["settings"], {"server_url": f"{SERVER}/bower", "api_key": "***"})

    def test_a_bare_edit_that_keeps_both_calls_nothing(self) -> None:
        api = self._api()
        self._ctx(api)
        stdin, prompt, secret = self._ask(address=SERVER, key="")
        with stdin, prompt, secret:
            _crud.edit.__wrapped__("c1", url=None, key=False, dry_run=False, yes=True)
        api.update.assert_not_called()

    def test_a_bare_edit_to_another_server_without_a_key_is_refused(self) -> None:
        api = self._api()
        self._ctx(api)
        stdin, prompt, secret = self._ask(address="https://new.example.com", key="")
        with (
            stdin,
            prompt,
            secret,
            mock.patch.object(_crud, "_abort", side_effect=typer.Exit(1)) as abort,
            self.assertRaises(typer.Exit),
        ):
            _crud.edit.__wrapped__("c1", url=None, key=False, dry_run=False, yes=True)
        self.assertIn("Another server needs its own key", abort.call_args.args[0])
        api.update.assert_not_called()

    def test_a_bare_edit_to_another_server_asks_for_its_key_by_name(self) -> None:
        api = self._api()
        self._ctx(api)
        stdin, prompt, secret = self._ask(address="https://new.example.com", key="obw_new")
        with stdin, prompt, secret as asked:
            _crud.edit.__wrapped__("c1", url=None, key=False, dry_run=False, yes=True)
        # FAILS (it said "Enter keeps the saved one", then refused Enter) without asking for its key.
        self.assertEqual(asked.call_args.args[0], "OpenBower API key for new.example.com")
        self.assertEqual(api.update.call_args.args[1]["settings"]["api_key"], "obw_new")

    def test_a_bare_edit_sends_a_typed_key(self) -> None:
        api = self._api()
        self._ctx(api)
        stdin, prompt, secret = self._ask(address=SERVER, key="obw_typed")
        with stdin, prompt, secret:
            _crud.edit.__wrapped__("c1", url=None, key=False, dry_run=False, yes=True)
        self.assertEqual(api.update.call_args.args[1]["settings"], {"server_url": SERVER, "api_key": "obw_typed"})

    def test_a_bad_address_is_refused_before_the_key_is_asked_for(self) -> None:
        api = self._api()
        self._ctx(api)
        stdin, prompt, secret = self._ask(address="ftp://oops", key="obw_key")
        with (
            stdin,
            prompt,
            secret as asked,
            mock.patch.object(_crud, "_abort_union_validation_error", side_effect=typer.Exit(1)),
            self.assertRaises(typer.Exit),
        ):
            _crud.edit.__wrapped__("c1", url=None, key=False, dry_run=False, yes=True)
        asked.assert_not_called()

    def test_a_bare_edit_piped_is_refused_before_anything(self) -> None:
        api = self._api()
        self._ctx(api)
        with (
            mock.patch.object(_crud.sys, "stdin", _stdin(tty=False)),
            mock.patch.object(_crud, "_abort", side_effect=typer.Exit(1)) as abort,
            self.assertRaises(typer.Exit),
        ):
            _crud.edit.__wrapped__("c1", url=None, key=False, dry_run=False, yes=True)
        self.assertIn("--url, --key", abort.call_args.args[0])
        api.get.assert_not_called()

    def test_an_edit_with_key_reads_a_new_one(self) -> None:
        api = self._api()
        self._ctx(api)
        with mock.patch.object(_crud, "_read_secret_from", return_value="obw_new"):
            _crud.edit.__wrapped__("c1", url=None, key=True, dry_run=False, yes=True)
        self.assertEqual(api.update.call_args.args[1]["settings"], {"server_url": SERVER, "api_key": "obw_new"})

    def test_piped_without_yes_is_refused_before_the_key_or_any_call(self) -> None:
        api = self._api()
        self._ctx(api)
        with (
            mock.patch.object(_crud, "_read_secret_from") as read,
            mock.patch.object(_crud.sys, "stdin", _stdin(tty=False)),
            mock.patch.object(secrets, "console") as console,
            self.assertRaises(typer.Exit),
        ):
            _crud.create.__wrapped__(ConnectionKind.OPENBOWER, url=SERVER, dry_run=False, yes=False)
        # FAILS if the key is read and the service's check spent before refusing.
        read.assert_not_called()
        api.create.assert_not_called()
        # Said as `webhook` says it.
        self.assertEqual(
            console.warn.call_args.args[0],
            "Piped input: can't prompt for confirmation. Re-run with --yes to create, or --dry-run to check only.",
        )

    def test_an_address_the_server_would_refuse_is_said_before_any_call(self) -> None:
        api = self._api()
        self._ctx(api)
        with (
            mock.patch.object(_crud, "_read_secret_from", return_value="obw_key"),
            mock.patch.object(_crud, "_abort_union_validation_error", side_effect=typer.Exit(1)) as refused,
            self.assertRaises(typer.Exit),
        ):
            _crud.create.__wrapped__(ConnectionKind.OPENBOWER, url=f"{SERVER}/#x", dry_run=False, yes=True)
        self.assertIn("server_url", str(refused.call_args.args[0]))
        api.create.assert_not_called()


class ConnectionRenderTests(unittest.TestCase):
    def test_an_empty_setting_shows_the_shared_dash(self) -> None:
        from openmagpie.commands.connection import _render

        with mock.patch.object(_render, "console") as console:
            console.EMPTY = "-"
            _render._print_connection(_wire(settings={"server_url": None, "api_key": "***"}), "Connection c1")
        rows = console.table.call_args.args[0]
        # FAILS (`None`, or a blank cell) if it isn't the dash every detail view uses.
        self.assertIn(("server_url", "-"), rows)


class ConnectionCheckTests(unittest.TestCase):
    def _check(self, answer: ConnectionCheckResponse) -> tuple[mock.Mock, mock.Mock]:
        """Against a server from before Check now (its route a 404 page)."""
        api = mock.Mock()
        api.get.return_value = _wire()
        api.check_now.side_effect = ApiError(404, "<html>Not Found</html>")
        api.check.return_value = answer
        with mock.patch.object(_check, "app_ctx") as ctx, mock.patch.object(_check, "console") as console:
            ctx.return_value.api.connection = api
            try:
                _check.check.__wrapped__("c1")
            except typer.Exit as exc:
                console.exit_code = exc.exit_code
        return api, console

    def test_an_older_server_is_checked_the_old_way_with_the_saved_key(self) -> None:
        api, console = self._check(ConnectionCheckResponse(ok=True, duration_ms=12))
        self.assertEqual(console.success.call_args.args[0], "OpenBower works | 12 ms")
        body = api.check.call_args.args[0]
        self.assertEqual((body["connection_id"], body["settings"]["api_key"]), ("c1", "***"))

    def test_a_refused_key_says_why_and_exits_1(self) -> None:
        _api, console = self._check(ConnectionCheckResponse(ok=False, error="OpenBower didn't accept this key."))
        self.assertIn("didn't accept this key", console.error.call_args.args[0])
        self.assertEqual(console.exit_code, 1)


if __name__ == "__main__":
    unittest.main()
