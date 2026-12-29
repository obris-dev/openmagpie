"""`magpie connection` and a kind this version doesn't know (a newer
server's): listed and shown as its plain name with the upgrade hint once,
never failing the read; refused on edit and check before any key is read;
deletable. Stdlib `unittest`; run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from datetime import UTC, datetime
from typing import Any
from unittest import mock

import typer

from openmagpie.commands.connection import _check, _crud, _delete, _kinds
from openmagpie.http.errors import ApiError
from openmagpie_schema.connection_status import ConnectionStatusResponse
from openmagpie_schema.connections import ConnectionKind, ConnectionListResponse, ConnectionWire


def _wire(kind: str, connection_id: str) -> ConnectionWire:
    return ConnectionWire.model_validate(
        {"id": connection_id, "kind": kind, "settings": {"server_url": "https://x.example.com"}, "user_id": "u"}
    )


NEWER = _wire("openai_compatible", "c2")
KNOWN = _wire("openbower", "c1")


class ReadTests(unittest.TestCase):
    def test_a_list_holding_a_newer_kind_reads_every_row_and_hints_once(self) -> None:
        # FAILS (a whole-list "incompatible versions" exit) if the read refuses an unknown kind.
        page = ConnectionListResponse.model_validate({"items": [KNOWN.model_dump(), NEWER.model_dump()]})
        self.assertEqual([row.kind for row in page.items], [ConnectionKind.OPENBOWER, "openai_compatible"])
        with mock.patch.object(_kinds, "console") as console:
            _kinds.say_newer_kinds(page.items)
        self.assertEqual(console.warn.call_count, 1)
        self.assertIn("c2", console.warn.call_args.args[0])
        console.hint.assert_called_once_with(_kinds.UPGRADE_HINT)

    def test_a_newer_kind_is_called_by_its_plain_name(self) -> None:
        self.assertEqual((_kinds.label(KNOWN), _kinds.label(NEWER)), ("OpenBower", "openai_compatible"))


class RefusalTests(unittest.TestCase):
    def _api(self, connection: ConnectionWire) -> mock.Mock:
        api = mock.Mock()
        api.get.return_value = connection
        return api

    def _ctx(self, module: Any, api: mock.Mock):
        ctx = mock.patch.object(module, "app_ctx")
        ctx.start().return_value.api.connection = api
        self.addCleanup(ctx.stop)

    def test_edit_of_a_newer_kind_is_refused_before_any_key_is_read(self) -> None:
        api = self._api(NEWER)
        self._ctx(_crud, api)
        with (
            mock.patch.object(_crud, "_read_secret_from") as read,
            mock.patch.object(_kinds, "console") as console,
            self.assertRaises(typer.Exit),
        ):
            _crud.edit.__wrapped__("c2", url=None, key=True, dry_run=False, yes=True)
        read.assert_not_called()
        api.update.assert_not_called()
        self.assertIn("newer than this magpie", console.error.call_args.args[0])

    def test_a_newer_kind_is_checked_by_the_server_with_no_fix_hint(self) -> None:
        api = self._api(NEWER)
        api.check_now.return_value = ConnectionStatusResponse(
            available=False, unreachable_reason="Can't reach it.", field="url", checked_at=datetime.now(UTC)
        )
        self._ctx(_check, api)
        with mock.patch.object(_check, "console") as console, self.assertRaises(typer.Exit):
            _check.check.__wrapped__("c2")
        # FAILS (refused before the check) if Check now, which sends no settings, still needs the kind's.
        api.check_now.assert_called_once_with("c2")
        console.hint.assert_not_called()

    def test_on_an_older_server_a_newer_kind_is_refused_before_its_settings_are_sent(self) -> None:
        api = self._api(NEWER)
        api.check_now.side_effect = ApiError(404, "<html>Not Found</html>")
        self._ctx(_check, api)
        with mock.patch.object(_kinds, "console"), self.assertRaises(typer.Exit):
            _check.check.__wrapped__("c2")
        api.check.assert_not_called()

    def test_a_newer_kind_can_still_be_deleted(self) -> None:
        api = self._api(NEWER)
        self._ctx(_delete, api)
        with mock.patch.object(_delete, "console") as console:
            _delete.delete.__wrapped__("c2", yes=True)
        api.delete.assert_called_once_with("c2")
        self.assertIn("Disconnected openai_compatible", console.success.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
