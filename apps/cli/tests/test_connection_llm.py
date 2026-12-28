"""`magpie connection` for an LLM (`openai_compat`): create needs a model,
is named for its host unless given a name, reads a key only with --key and
never looks for one already there (an account keeps several); edit sends
only the LLM settings given; list shows each kind's address; and a check
says the models the LLM serves. Stdlib `unittest`; run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

import typer

from openmagpie.commands.connection import _check, _crud, _render
from openmagpie_schema.connections import (
    ConnectionCheckResponse,
    ConnectionKind,
    ConnectionMutationResponse,
    ConnectionWire,
)

LLM_URL = "http://ollama.example.com:11434/v1"


def _llm_wire(**fields: Any) -> ConnectionWire:
    settings = {"base_url": LLM_URL, "api_key": "", "default_model": "m1", "reasoning_effort": None}
    return ConnectionWire.model_validate(
        {
            "id": "c2",
            "kind": "openai_compat",
            "name": "Home",
            "is_default": True,
            "settings": settings,
            "user_id": "u1",
            **fields,
        }
    )


def _mutation(body: dict[str, Any], dry_run: bool) -> ConnectionMutationResponse:
    return ConnectionMutationResponse(
        id=None if dry_run and "id" not in body else "c2",
        kind=ConnectionKind.OPENAI_COMPAT,
        name=body.get("name", "Home"),
        settings=body["settings"],
        user_id="u1",
        dry_run=dry_run,
    )


class LLMConnectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.api = mock.Mock()
        self.api.create.side_effect = lambda body, dry_run=False: _mutation(body, dry_run)
        self.api.update.side_effect = lambda cid, body, dry_run=False: _mutation({**body, "id": cid}, dry_run)
        self.api.get.return_value = _llm_wire()
        self.consoles: dict[object, mock.Mock] = {}
        for module in (_crud, _check):
            self._patch(module, "app_ctx").return_value.api.connection = self.api
            self.consoles[module] = self._patch(module, "console")
        self.read = self._patch(_crud, "_read_secret_from", return_value="sk-test")

    def _patch(self, target: object, name: str, **kwargs: Any) -> mock.Mock:
        patcher = mock.patch.object(target, name, **kwargs)
        started = patcher.start()
        self.addCleanup(patcher.stop)
        return started

    def _create(self, **flags: Any) -> dict[str, Any]:
        _crud.create.__wrapped__(ConnectionKind.OPENAI_COMPAT, url=LLM_URL, dry_run=False, yes=True, **flags)
        return self.api.create.call_args.args[0]

    def test_create_is_named_for_its_host_and_reads_no_key_without_key(self) -> None:
        body = self._create(model="m1")
        self.assertEqual(
            (body["name"], body["settings"]["default_model"], body["settings"]["api_key"]),
            ("ollama.example.com", "m1", ""),
        )
        self.assertNotIn("is_default", body)  # the server makes a first one the default
        self.read.assert_not_called()
        self.api.list.assert_not_called()  # several per account: none looked for

    def test_create_with_key_name_and_default(self) -> None:
        body = self._create(model="m1", name="Hosted", default=True, key=True)
        self.assertEqual((body["name"], body["is_default"], body["settings"]["api_key"]), ("Hosted", True, "sk-test"))

    def test_create_needs_a_model(self) -> None:
        abort = self._patch(_crud, "_abort", side_effect=typer.Exit(1))
        with self.assertRaises(typer.Exit):
            self._create()
        self.assertIn("--model <model>", abort.call_args.args[0])
        self.api.create.assert_not_called()

    def test_openbower_refuses_the_llm_flags(self) -> None:
        abort = self._patch(_crud, "_abort", side_effect=typer.Exit(1))
        with self.assertRaises(typer.Exit):
            _crud.create.__wrapped__(ConnectionKind.OPENBOWER, url="https://openbower.example.com", model="m", yes=True)
        self.assertIn("are for an LLM", abort.call_args.args[0])

    def test_edit_sends_only_what_it_was_given(self) -> None:
        _crud.edit.__wrapped__("c2", url=None, key=False, model="m2", dry_run=False, yes=True)
        body = self.api.update.call_args.args[1]
        self.assertEqual(body["settings"]["default_model"], "m2")
        self.assertNotIn("name", body)
        self.assertNotIn("is_default", body)
        _crud.edit.__wrapped__("c2", url=None, key=False, default=True, name="Away", dry_run=False, yes=True)
        body = self.api.update.call_args.args[1]
        self.assertEqual((body["name"], body["is_default"]), ("Away", True))

    def test_list_shows_each_kinds_address(self) -> None:
        self.assertEqual(_render.connection_record(_llm_wire())["address"], LLM_URL)

    def test_a_check_says_its_models(self) -> None:
        self.api.check.return_value = ConnectionCheckResponse(ok=True, duration_ms=3, models=["m1", "m2"])
        _check.check.__wrapped__("c2")
        self.consoles[_check].log.assert_called_with("Models: m1, m2")


if __name__ == "__main__":
    unittest.main()
