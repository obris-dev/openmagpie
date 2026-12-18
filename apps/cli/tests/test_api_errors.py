"""How the CLI prints a server's refusal: a coded 400 as its message, a
serializer's 400 as one line per field, a request refused for want of a
connection as what's wrong plus the command that fixes it.

Stdlib unittest. Run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from unittest import mock

from openmagpie.commands._shared import errors
from openmagpie.http import ApiError


class PrintApiErrorTests(unittest.TestCase):
    def _printed(self, status: int, body: object) -> list[str]:
        with mock.patch.object(errors, "console") as console:
            errors._print_api_error(ApiError(status, body))
        return [call.args[0] for call in console.error.call_args_list]

    def test_a_coded_refusal_prints_its_detail_not_a_field_named_error(self) -> None:
        detail = "Step 2 (webhook) leaves out its saved `fields`: send `fields: {}` to clear it"
        lines = self._printed(400, {"error": "client_outdated", "detail": detail})
        self.assertEqual(lines, [f"Refused: {detail}"])

    def test_a_field_error_is_still_one_line_per_field(self) -> None:
        lines = self._printed(400, {"config": {"fields.who": ["names no item field"]}})
        self.assertEqual(lines[0], "Validation error:")
        self.assertIn("fields.who", lines[1])

    def test_a_404_page_means_the_server_has_no_such_route(self) -> None:
        # The API's own 404s are JSON; an HTML page is a server without the route.
        with mock.patch.object(errors, "_server_url", return_value="https://magpie.example.com"):
            lines = self._printed(404, "<!DOCTYPE html><title>Page not found</title>")
        self.assertEqual(
            lines,
            [
                "The OpenMagpie server at https://magpie.example.com doesn't have this command yet (HTTP 404). "
                "Update the server, or check the URL is correct."
            ],
        )
        self.assertEqual(
            self._printed(404, {"error": "not_found", "detail": "no webhook wh1"}),
            ["Server returned an error (HTTP 404). no webhook wh1"],
        )


def _needed(error: str, *, fields: list[str], connection_id: str | None = "c1", kind: str = "openbower") -> dict:
    return {"error": error, "kind": kind, "connection_id": connection_id, "fields": fields, "detail": "What's wrong."}


class ConnectionNeededTests(unittest.TestCase):
    def _printed(self, body: object) -> tuple[list[str], list[str]]:
        with mock.patch.object(errors, "console") as console:
            errors._print_api_error(ApiError(409, body))
        return (
            [call.args[0] for call in console.error.call_args_list],
            [call.args[0] for call in console.hint.call_args_list],
        )

    def test_each_refusal_says_whats_wrong_then_the_command_that_fixes_it(self) -> None:
        cases = [
            (
                _needed("connection_missing", fields=["server_url", "api_key"], connection_id=None),
                "Connect it: `magpie connection create --kind openbower --url <address>`.",
            ),
            (
                _needed("connection_reconnect", fields=["api_key"]),
                "Enter it again: `magpie connection edit c1 --key`.",
            ),
            (
                _needed("connection_reconnect", fields=["server_url", "api_key"]),
                "Enter it again: `magpie connection edit c1 --url <address> --key`.",
            ),
        ]
        for body, fix in cases:
            with self.subTest(fix=fix):
                self.assertEqual(self._printed(body), (["What's wrong."], [fix]))

    def test_a_kind_this_version_doesnt_know_says_to_upgrade(self) -> None:
        _errors, hints = self._printed(_needed("connection_missing", fields=[], kind="openai_compatible"))
        self.assertIn("magpie upgrade", hints[0])

    def test_any_other_409_prints_as_before(self) -> None:
        lines, hints = self._printed({"error": "webhook_in_use", "detail": "In use."})
        self.assertEqual((lines, hints), (["Server returned an error (HTTP 409). In use."], []))
