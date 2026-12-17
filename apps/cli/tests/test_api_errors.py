"""How the CLI prints a server's refusal: a coded 400 as its message, a
serializer's 400 as one line per field.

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
