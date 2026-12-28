"""`magpie connection` and an LLM connection before this magpie can create
one: listed with its address, its missing-connection hint not a create that
fails, a keyless one movable to another server, create refused saying so.
Stdlib `unittest`; run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from unittest import mock

import typer

from openmagpie.commands._shared.connections import connection_fix
from openmagpie.commands.connection import _crud, _kinds, _render
from openmagpie.commands.connection._render import _CONNECTION_COLUMNS, connection_record
from openmagpie_schema.connections import ConnectionKind, ConnectionWire

LLM_SETTINGS = {"api": "openai_compat", "base_url": "http://ollama.test:11434/v1", "api_key": "", "default_model": "m"}


def _llm(settings: dict | None = None) -> ConnectionWire:
    return ConnectionWire.model_validate(
        {
            "id": "c3",
            "kind": "llm",
            "name": "ollama",
            "is_default": True,
            "settings": settings or LLM_SETTINGS,
            "user_id": "u",
        }
    )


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

    def test_no_llm_leaves_the_servers_words_without_a_create_that_fails(self) -> None:
        body = {"error": "connection_missing", "kind": "llm", "detail": "No LLM.", "fields": []}
        self.assertIsNone(connection_fix(body))
        openbower = {**body, "kind": "openbower"}
        self.assertIn("magpie connection create --kind openbower", connection_fix(openbower) or "")


class LLMEditTests(unittest.TestCase):
    def setUp(self) -> None:
        ctx = mock.patch.object(_crud, "app_ctx")
        self.api = ctx.start().return_value.api.connection
        self.addCleanup(ctx.stop)
        self.api.get.return_value = _llm()

    def test_a_keyless_one_moves_to_another_server(self) -> None:
        with mock.patch.object(_crud, "_run_mutation") as run:
            _crud.edit.__wrapped__("c3", url="http://laptop.test:1234/v1", key=False, dry_run=False, yes=True)
        # FAILS (the "a key isn't kept for another server" refusal) if a key left empty counts as one.
        body = run.call_args.args[1]
        self.assertEqual(body["settings"]["base_url"], "http://laptop.test:1234/v1")
        # An edit that doesn't say keeps the name and the default (null), as an older server reads it.
        self.assertEqual((body["name"], body["is_default"]), (None, None))

    def test_create_is_refused_saying_it_cant_yet(self) -> None:
        with mock.patch.object(_kinds, "console") as console, self.assertRaises(typer.Exit):
            _crud.create.__wrapped__(ConnectionKind.LLM, url="http://ollama.test/v1", dry_run=True, yes=True)
        self.assertIn("can't create LLM connections yet", console.error.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
