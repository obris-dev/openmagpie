"""`magpie auth login` surfaces the server's reason when it refuses to start
the device flow (e.g. a hosted deployment that hosts no accounts).

Stdlib `unittest`, like the rest of the CLI tests. Run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import unittest
from unittest import mock

from openmagpie.commands import auth as auth_commands
from openmagpie.http import ApiError

_HOSTED_REFUSAL = {
    "error": "hosted_deployment",
    "detail": "This deployment doesn't host accounts. Run OpenMagpie yourself: https://github.com/obris-dev/openmagpie",
}


class LoginRefusalTests(unittest.TestCase):
    def _login_refused(self, status: int, body: object) -> list[str]:
        ac = mock.MagicMock()
        ac.api.auth.create_device_session.side_effect = ApiError(status, body)
        errors: list[str] = []
        with (
            mock.patch.object(auth_commands, "_ambient_token_set", return_value=False),
            mock.patch.object(auth_commands, "app_ctx", return_value=ac),
            mock.patch("openmagpie.console.error", side_effect=errors.append),
            self.assertRaises(auth_commands.typer.Exit) as exited,
        ):
            auth_commands.login(token=False, no_browser=True)
        self.assertEqual(exited.exception.exit_code, 1)
        return errors

    def test_a_hosted_refusal_shows_the_servers_reason(self) -> None:
        errors = self._login_refused(403, _HOSTED_REFUSAL)

        self.assertEqual(len(errors), 1)
        self.assertIn("HTTP 403", errors[0])
        self.assertIn("doesn't host accounts", errors[0])
        self.assertIn("https://github.com/obris-dev/openmagpie", errors[0])

    def test_a_refusal_without_a_body_still_names_the_status(self) -> None:
        errors = self._login_refused(502, None)

        self.assertEqual(errors, ["Server returned an error (HTTP 502)."])


if __name__ == "__main__":
    unittest.main()
