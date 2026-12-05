"""Two magpie processes sharing one stored login.

Each process loads the config once. If another process rotates the login in
the meantime, refreshing with the in-memory token would present a rotated-away
token, which the server treats as theft and answers by signing out the whole
login. So a refresh reads the stored login first, and on a race (409) or a
refusal (401) checks again before trusting its own copy.

Stdlib `unittest`, like the rest of the CLI tests. Run with:
  uv run --package openmagpie python -m unittest discover -s apps/cli/tests
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from unittest import mock

import httpx

from openmagpie import http as http_module
from openmagpie.config import Config, load, save
from openmagpie.http import AuthError, MagpieClient

_SERVER = "http://magpie.test"


def _login(access: str, refresh: str, *, expires_in: timedelta) -> Config:
    return Config(
        server_url=_SERVER,
        access_token=access,
        refresh_token=refresh,
        token_expires_at=datetime.now(UTC) + expires_in,
    )


class SharedLoginRefreshTests(unittest.TestCase):
    def setUp(self) -> None:
        self._home = tempfile.mkdtemp()
        home = mock.patch.dict(os.environ, {"HOME": self._home})
        home.start()
        self.addCleanup(home.stop)
        self.addCleanup(shutil.rmtree, self._home, ignore_errors=True)
        settle = mock.patch.object(http_module, "REFRESH_RACE_SETTLE_SECONDS", 0)
        settle.start()
        self.addCleanup(settle.stop)
        self.presented: list[str] = []

    def _client(self, config: Config, answer: Callable[[str], httpx.Response]) -> MagpieClient:
        def handler(request: httpx.Request) -> httpx.Response:
            token = json.loads(request.content)["refresh_token"]
            self.presented.append(token)
            return answer(token)

        client = MagpieClient(config)
        client._client = httpx.Client(base_url=_SERVER, transport=httpx.MockTransport(handler))
        self.addCleanup(client.close)
        return client

    @staticmethod
    def _never(_: str) -> httpx.Response:
        raise AssertionError("the refresh endpoint should not be called")

    def test_a_login_another_process_rotated_is_adopted_without_refreshing(self) -> None:
        stale = _login("a1", "r1", expires_in=timedelta(seconds=-1))
        save(_login("a2", "r2", expires_in=timedelta(hours=1)))
        client = self._client(stale, self._never)

        client._refresh()

        self.assertEqual(self.presented, [])
        self.assertEqual((stale.access_token, stale.refresh_token), ("a2", "r2"))

    def test_a_race_waits_for_the_winner_and_uses_its_pair(self) -> None:
        mine = _login("a1", "r1", expires_in=timedelta(seconds=-1))
        save(mine)

        def winner_saves_then_409(_: str) -> httpx.Response:
            save(_login("a2", "r2", expires_in=timedelta(hours=1)))
            return httpx.Response(409, json={"error": "refresh_in_flight"})

        client = self._client(mine, winner_saves_then_409)

        client._refresh()

        self.assertEqual(len(self.presented), 1)
        self.assertEqual(mine.refresh_token, "r2")

    def test_a_refusal_does_not_wipe_a_newer_login_on_disk(self) -> None:
        mine = _login("a1", "r1", expires_in=timedelta(seconds=-1))
        save(mine)

        def other_saves_then_401(_: str) -> httpx.Response:
            save(_login("a2", "r2", expires_in=timedelta(hours=1)))
            return httpx.Response(401, json={"error": "revoked_refresh_token"})

        client = self._client(mine, other_saves_then_401)

        client._refresh()

        self.assertEqual(load().refresh_token, "r2")
        self.assertEqual(mine.refresh_token, "r2")

    def test_a_refusal_of_the_stored_login_still_signs_out(self) -> None:
        mine = _login("a1", "r1", expires_in=timedelta(seconds=-1))
        save(mine)
        client = self._client(mine, lambda _: httpx.Response(401, json={"error": "revoked_refresh_token"}))

        with self.assertRaises(AuthError):
            client._refresh()

        self.assertIsNone(load().refresh_token)

    def test_a_login_stored_for_another_server_is_not_adopted(self) -> None:
        # Switching environments in another terminal isn't a rotation.
        mine = _login("a1", "r1", expires_in=timedelta(seconds=-1))
        other = _login("a2", "r2", expires_in=timedelta(hours=1))
        other.server_url = "http://elsewhere.test"
        save(other)
        client = self._client(
            mine,
            lambda _: httpx.Response(200, json={"access_token": "a3", "refresh_token": "r3", "expires_in": 3600}),
        )

        client._refresh()

        self.assertEqual(self.presented, ["r1"])
        self.assertEqual(mine.refresh_token, "r3")

    def test_a_request_refused_mid_race_retries_with_the_adopted_login(self) -> None:
        mine = _login("a1", "r1", expires_in=timedelta(hours=1))
        save(mine)
        seen: list[str | None] = []

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/tokens/refresh"):
                save(_login("a2", "r2", expires_in=timedelta(hours=1)))
                return httpx.Response(401, json={"error": "revoked_refresh_token"})
            seen.append(request.headers.get("Authorization"))
            ok = request.headers.get("Authorization") == "Bearer a2"
            return httpx.Response(200 if ok else 401, json={"ok": ok})

        client = MagpieClient(mine)
        client._client = httpx.Client(base_url=_SERVER, transport=httpx.MockTransport(handler))
        self.addCleanup(client.close)

        self.assertEqual(client.get("/v1/auth/me"), {"ok": True})
        self.assertEqual(seen, ["Bearer a1", "Bearer a2"])


if __name__ == "__main__":
    unittest.main()
