"""`magpie connection` and LLM connections: listed with their address, name
and default; created with a default model, a name and no key unless --key;
edited by model, name, reasoning or default; checked with Check now (its
models, what's wrong and the fix); the default's delete says how to free it.
Stdlib `unittest`; run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from datetime import UTC, datetime
from typing import Any
from unittest import mock

import typer

from openmagpie.commands._shared.connections import connection_fix
from openmagpie.commands.connection import _check, _crud, _delete, _render
from openmagpie.commands.connection._render import _CONNECTION_COLUMNS, connection_record
from openmagpie.http.errors import ApiError
from openmagpie_schema.connection_checks import LLMCheckResponse
from openmagpie_schema.connection_status import ConnectionStatusResponse
from openmagpie_schema.connections import ConnectionKind, ConnectionListResponse, ConnectionWire, ReasoningEffort

LLM_SETTINGS = {"api": "openai_compat", "base_url": "http://ollama.test:11434/v1", "api_key": "", "default_model": "m"}
NOW = datetime.now(UTC)


def _llm(settings: dict | None = None, **fields: Any) -> ConnectionWire:
    return ConnectionWire.model_validate(
        {
            "id": "c3",
            "kind": "llm",
            "name": "ollama",
            "is_default": True,
            "settings": settings or LLM_SETTINGS,
            "user_id": "u",
            **fields,
        }
    )


def _create(**flags: Any) -> None:
    given: dict[str, Any] = {"url": "http://ollama.test:11434/v1", "model": "m", "name": None, "reasoning": None}
    given |= {"default": False, "key": False, "dry_run": False, "yes": True}
    _crud.create.__wrapped__(ConnectionKind.LLM, **(given | flags))


def _edit(**flags: Any) -> None:
    given: dict[str, Any] = {
        "url": None,
        "key": False,
        "model": None,
        "name": None,
        "reasoning": None,
        "no_reasoning": False,
        "default": False,
    }
    given |= {"dry_run": False, "yes": True}
    _crud.edit.__wrapped__("c3", **(given | flags))


class LLMRowTests(unittest.TestCase):
    def test_a_list_row_shows_its_address_name_and_default(self) -> None:
        record = connection_record(_llm())
        self.assertEqual(
            (record["address"], record["name"], record["is_default"]), ("http://ollama.test:11434/v1", "ollama", True)
        )
        fmt = {c.header: c.fmt for c in _CONNECTION_COLUMNS}["DEFAULT"]
        self.assertEqual((fmt and fmt(True), fmt and fmt(False)), ("yes", "-"))

    def test_the_detail_view_shows_its_name_and_default_as_the_list_does(self) -> None:
        with mock.patch.object(_render.console, "table") as table, mock.patch.object(_render.console, "header"):
            _render._print_connection(_llm(), "Connection")
        rows = dict(table.call_args.args[0])
        self.assertEqual((rows["name"], rows["default"]), ("ollama", "yes"))

    def test_a_row_of_an_api_this_magpie_doesnt_know_shows_none(self) -> None:
        self.assertEqual(connection_record(_llm({**LLM_SETTINGS, "api": "anthropic"}))["address"], "")

    def test_no_llm_says_how_to_create_one(self) -> None:
        body = {"error": "connection_missing", "kind": "llm", "detail": "No LLM.", "fields": []}
        # FAILS (None, the server's words alone) if the LLM's create command isn't offered.
        self.assertIn("magpie connection create --kind llm --url <address> --model <model>", connection_fix(body) or "")

    def test_a_refusal_over_its_model_says_to_pick_another(self) -> None:
        body: dict[str, Any] = {"error": "connection_reconnect", "kind": "llm", "connection_id": "c3", "detail": "x"}
        body["fields"] = ["default_model"]
        # FAILS (`edit c3`, which asks only for the address and key) if the LLM's model isn't offered.
        self.assertEqual(connection_fix(body), "Pick a model it serves: `magpie connection edit c3 --model <model>`.")


class _Api(unittest.TestCase):
    def setUp(self) -> None:
        self.api = mock.Mock()
        for module in (_crud, _check, _delete):
            patcher = mock.patch.object(module, "app_ctx")
            patcher.start().return_value.api.connection = self.api
            self.addCleanup(patcher.stop)
        self.api.get.return_value = _llm()
        self.api.list.return_value = ConnectionListResponse(items=[])
        run = mock.patch.object(_crud, "_run_mutation")
        self.run_mutation = run.start()
        self.addCleanup(run.stop)
        console = mock.patch.object(_crud, "console")
        self.console = console.start()
        self.addCleanup(console.stop)

    def body(self) -> dict[str, Any]:
        return self.run_mutation.call_args.args[1]


class LLMCreateTests(_Api):
    def test_an_llm_is_made_with_its_model_name_and_default_and_no_key(self) -> None:
        with mock.patch.object(_crud, "_read_secret_from") as read:
            _create(name="home", default=True, reasoning=ReasoningEffort.LOW)
        body = self.body()
        # FAILS ("can't create LLM connections yet") if create still refuses an LLM.
        self.assertEqual(body["settings"]["api"], "openai_compat")
        self.assertEqual((body["settings"]["default_model"], body["settings"]["reasoning_effort"]), ("m", "low"))
        self.assertEqual((body["name"], body["is_default"], body["settings"]["api_key"]), ("home", True, ""))
        # FAILS (a key asked for a local LLM) if a key is read without --key.
        read.assert_not_called()
        # FAILS ("already connected") if the one-per-account look runs for a kind kept several of.
        self.api.list.assert_not_called()

    def test_with_key_its_key_is_read_from_a_pipe_or_the_prompt_only(self) -> None:
        with mock.patch.object(_crud, "_read_secret_from", return_value="sk-test") as read:
            _create(key=True)
        # FAILS (one LLM's key sent to another's server) if an env var is shared by every LLM.
        self.assertIsNone(read.call_args.args[0])
        self.assertEqual(self.body()["settings"]["api_key"], "sk-test")

    def test_an_llm_needs_its_default_model(self) -> None:
        with mock.patch.object(_crud, "_abort", side_effect=typer.Exit(1)) as abort, self.assertRaises(typer.Exit):
            _create(model=None)
        # FAILS (the server's "Field required" after a call) if the model isn't asked for first.
        self.assertIn("--model <model>", abort.call_args.args[0])
        self.run_mutation.assert_not_called()

    def test_openbower_refuses_an_llms_flags_before_anything(self) -> None:
        with mock.patch("openmagpie.commands.connection._flags._abort", side_effect=typer.Exit(1)) as abort:
            with self.assertRaises(typer.Exit):
                _crud.create.__wrapped__(
                    ConnectionKind.OPENBOWER,
                    url="https://openbower.example.com",
                    model="m",
                    name="x",
                    reasoning=None,
                    default=False,
                    key=False,
                    dry_run=False,
                    yes=True,
                )
        self.assertEqual(abort.call_args.args[0], "OpenBower connections don't take --name, --model.")
        self.run_mutation.assert_not_called()


class LLMEditTests(_Api):
    def test_a_keyless_one_moves_to_another_server(self) -> None:
        _edit(url="http://laptop.test:1234/v1")
        # FAILS (the "a key isn't kept for another server" refusal) if a key left empty counts as one.
        body = self.body()
        self.assertEqual(body["settings"]["base_url"], "http://laptop.test:1234/v1")
        # An edit that doesn't say keeps the name and the default (null), as an older server reads it.
        self.assertEqual((body["name"], body["is_default"]), (None, None))

    def test_its_model_and_default_change_over_what_is_saved(self) -> None:
        self.api.get.return_value = _llm(is_default=False)
        _edit(model="m2", default=True, name="laptop")
        body = self.body()
        self.assertEqual(
            (body["settings"]["default_model"], body["settings"]["base_url"]), ("m2", LLM_SETTINGS["base_url"])
        )
        self.assertEqual((body["name"], body["is_default"]), ("laptop", True))

    def test_default_on_the_default_sends_nothing(self) -> None:
        _edit(default=True)
        # FAILS (a save that changes nothing) if --default on the default is sent.
        self.run_mutation.assert_not_called()
        self.assertIn("already the default", self.console.warn.call_args.args[0])

    def test_reasoning_is_set_and_unset(self) -> None:
        _edit(reasoning=ReasoningEffort.HIGH)
        self.assertEqual(self.body()["settings"]["reasoning_effort"], "high")
        self.api.get.return_value = _llm({**LLM_SETTINGS, "reasoning_effort": "high"})
        _edit(no_reasoning=True)
        # FAILS ("high" kept, sent to a model that rejects it) if --no-reasoning doesn't unset it.
        self.assertIsNone(self.body()["settings"]["reasoning_effort"])

    def test_reasoning_and_no_reasoning_together_are_refused(self) -> None:
        with mock.patch("openmagpie.commands.connection._flags._abort", side_effect=typer.Exit(1)) as abort:
            with self.assertRaises(typer.Exit):
                _edit(reasoning=ReasoningEffort.LOW, no_reasoning=True)
        self.assertIn("not both", abort.call_args.args[0])
        self.run_mutation.assert_not_called()


class LLMCheckTests(_Api):
    def _check(self, status: ConnectionStatusResponse) -> mock.Mock:
        self.api.check_now.return_value = status
        with mock.patch.object(_check, "console") as console:
            try:
                _check.check.__wrapped__("c3")
            except typer.Exit as exc:
                console.exit_code = exc.exit_code
        return console

    def test_one_that_works_lists_its_models_its_default_marked(self) -> None:
        console = self._check(ConnectionStatusResponse(available=True, available_models=["m", "m2"], checked_at=NOW))
        self.assertEqual(console.success.call_args.args[0], "LLM ollama works | models: m (default), m2")
        # FAILS (nothing kept, no lock) if it still checks through /v1/connections/check.
        self.api.check.assert_not_called()

    def test_a_model_it_doesnt_serve_says_so_and_how_to_pick_another(self) -> None:
        status = ConnectionStatusResponse(
            available=True,
            available_models=["m2"],
            problem="It doesn't serve m.",
            field="default_model",
            checked_at=NOW,
        )
        console = self._check(status)
        self.assertEqual((console.error.call_args.args[0], console.exit_code), ("LLM ollama: It doesn't serve m.", 1))
        self.assertIn("edit c3 --model <model>", console.hint.call_args.args[0])

    def test_one_with_a_key_it_cant_reach_hints_a_new_address_and_its_key(self) -> None:
        self.api.get.return_value = _llm({**LLM_SETTINGS, "api_key": "***"})
        status = ConnectionStatusResponse(
            available=False, unreachable_reason="Can't reach it.", field="base_url", checked_at=NOW
        )
        console = self._check(status)
        # FAILS (the edit refused: a saved key isn't sent to another server) without --key.
        self.assertTrue(console.hint.call_args.args[0].endswith("--url <address> --key`."))

    def test_a_server_older_than_check_now_still_lists_its_models(self) -> None:
        self.api.check_now.side_effect = ApiError(404, "<html>Not Found</html>")
        self.api.check.return_value = LLMCheckResponse(ok=True, duration_ms=12, models=["m", "m2"])
        with mock.patch.object(_check, "console") as console:
            _check.check.__wrapped__("c3")
        self.assertEqual(console.success.call_args.args[0], "LLM ollama works | 12 ms | models: m (default), m2")

    def test_one_it_cant_reach_hints_a_new_address_without_a_key_it_never_had(self) -> None:
        status = ConnectionStatusResponse(
            available=False, unreachable_reason="Can't reach it.", field="base_url", checked_at=NOW
        )
        console = self._check(status)
        self.assertEqual(console.exit_code, 1)
        # FAILS (`--key`, for an LLM that takes none) if the address fix always asks for a key.
        self.assertTrue(console.hint.call_args.args[0].endswith("--url <address>`."))

    def test_a_check_already_running_shows_the_last_one(self) -> None:
        status = ConnectionStatusResponse(available=True, checked_at=NOW, checking=True)
        console = self._check(status)
        self.assertIn("already running", console.warn.call_args.args[0])
        self.assertIn("works", console.success.call_args.args[0])

    def test_one_never_checked_says_to_run_it_again(self) -> None:
        console = self._check(ConnectionStatusResponse(available=False, checking=True))
        self.assertEqual(console.exit_code, 1)
        self.assertIn("hasn't been checked yet", console.warn.call_args.args[0])

    def test_any_other_error_isnt_taken_for_an_older_server(self) -> None:
        self.api.check_now.side_effect = ApiError(404, {"detail": "Not found."})  # the API's own 404
        with self.assertRaises(ApiError):
            _check.check.__wrapped__("c3")
        self.api.check.assert_not_called()


class LLMDeleteTests(_Api):
    REFUSED = {"error": "default_delete_refused", "detail": "Make another one the default first."}

    def _delete(self) -> mock.Mock:
        with mock.patch.object(_delete, "console") as console, self.assertRaises(typer.Exit):
            _delete.delete.__wrapped__("c3", yes=True)
        return console

    def test_the_default_refused_says_which_to_make_the_default(self) -> None:
        self.api.delete.side_effect = ApiError(409, self.REFUSED)
        self.api.list.return_value = ConnectionListResponse(items=[_llm(), _llm(id="c4", is_default=False)])
        console = self._delete()
        self.assertEqual(console.error.call_args.args[0], self.REFUSED["detail"])
        # FAILS (the bare refusal) if the edit that frees the default isn't said.
        self.assertIn("magpie connection edit c4 --default", console.hint.call_args.args[0])

    def test_with_no_other_one_found_it_says_only_the_servers_words(self) -> None:
        self.api.delete.side_effect = ApiError(409, self.REFUSED)
        self.api.list.return_value = ConnectionListResponse(items=[_llm()])
        console = self._delete()
        # FAILS (a hint naming `<another id>`) if a hint is given with no other connection.
        console.hint.assert_not_called()

    def test_a_delete_that_lost_a_race_gets_no_default_hint(self) -> None:
        self.api.delete.side_effect = ApiError(409, {"detail": "Connection c3 changed while this edit was made."})
        self.api.list.return_value = ConnectionListResponse(items=[_llm(), _llm(id="c4", is_default=False)])
        with mock.patch.object(_delete, "console") as console, self.assertRaises(ApiError):
            _delete.delete.__wrapped__("c3", yes=True)
        # FAILS ("make another one the default") if any 409 on the default gets the hint.
        console.hint.assert_not_called()

    def test_one_a_step_runs_on_says_how_to_list_the_watches(self) -> None:
        used = {"error": "llm_connection_in_use", "detail": "Used in 1 watch (Hiring).", "watch_count": 1}
        self.api.delete.side_effect = ApiError(409, used)
        with mock.patch("openmagpie.commands._shared.in_use.console") as console, self.assertRaises(typer.Exit):
            _delete.delete.__wrapped__("c3", yes=True)
        self.assertEqual(console.error.call_args.args[0], used["detail"])
        # FAILS (the bare 409 error) if the in-use refusal isn't read for an LLM connection.
        console.hint.assert_called_once_with("List them: magpie watch list --connection c3")


if __name__ == "__main__":
    unittest.main()
