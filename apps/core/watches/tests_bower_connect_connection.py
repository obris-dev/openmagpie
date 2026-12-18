"""connect-bower and the account's OpenBower connection: a new signal is
created with the saved key, so a request with none is refused before any call
(and one OpenBower no longer accepts says to reconnect),
and an older client still sending a key is told to save it once. Split from
tests_bower_connect.py (the length cap)."""

import socket
from unittest import mock

import httpx
from cryptography.fernet import Fernet
from django.test import override_settings

from common.safe_http import SsrfBlocked
from connections.models import Connection
from vault.box import SecretBox
from vault.services import SecretService
from vault.testing import reseal_as_is
from watches.models import WatchAction
from watches.tests_bower_connect import API_URL, KEY, NEW, _created, _WatchWithSources


class BowerConnectConnectionTests(_WatchWithSources):
    def test_an_older_client_sending_a_key_is_told_to_save_it_once(self) -> None:
        with mock.patch("watches.services._bower_http.post") as post:
            resp = self.client.post(
                f"/v1/watches/{self.watch_id}/connect-bower", {"api_url": API_URL, "api_key": KEY}, format="json"
            )
        self.assertEqual(resp.status_code, 400, resp.content)
        # FAILS (under `new`, the route pydantic took) if the route is left in the path.
        self.assertEqual(list(resp.json()), ["__root__"])
        self.assertIn("magpie connection create --kind openbower", resp.content.decode())
        self.assertNotIn(KEY, resp.content.decode())
        post.assert_not_called()

    def test_with_no_openbower_connection_a_new_signal_is_refused_before_any_call(self) -> None:
        Connection.objects.filter(id=self.openbower.id).delete()
        with mock.patch("watches.services._bower_http.post") as post:
            for query in ("", "?dry_run=true"):
                with self.subTest(query=query):
                    resp = self.client.post(f"/v1/watches/{self.watch_id}/connect-bower{query}", NEW, format="json")
                    self.assertEqual(resp.status_code, 409, resp.content)
                    self.assertEqual(
                        resp.json(),
                        {
                            "error": "connection_missing",
                            "kind": "openbower",
                            "connection_id": None,
                            "fields": ["server_url", "api_key"],
                            "detail": "OpenBower isn't connected to this account.",
                        },
                    )
        post.assert_not_called()

    def test_a_saved_key_this_server_cant_open_says_reconnect_before_any_call(self) -> None:
        stranded = SecretBox(Fernet.generate_key().decode()).seal('{"api_key": "x"}')
        reseal_as_is(self.openbower.secret_id, stranded)
        with mock.patch("watches.services._bower_http.post") as post:
            resp = self.client.post(f"/v1/watches/{self.watch_id}/connect-bower", NEW, format="json")
        self.assertEqual(resp.status_code, 409, resp.content)
        self._assert_reconnect(resp.json(), fields=["api_key"], words="can't be read anymore")
        post.assert_not_called()

    def test_a_saved_row_todays_checks_refuse_says_reconnect_before_any_call(self) -> None:
        Connection.objects.filter(id=self.openbower.id).update(settings={"server_url": API_URL + "/#"})
        with mock.patch("watches.services._bower_http.post") as post:
            resp = self.client.post(f"/v1/watches/{self.watch_id}/connect-bower", NEW, format="json")
        # FAILS (a 500) if the stored row's ValidationError escapes.
        self.assertEqual(resp.status_code, 409, resp.content)
        self._assert_reconnect(resp.json(), fields=["server_url", "api_key"], words="doesn't pass today's checks")
        post.assert_not_called()

    def test_a_saved_key_openbower_no_longer_accepts_says_reconnect(self) -> None:
        for status in (401, 403):
            with self.subTest(status=status):
                refusal = httpx.Response(
                    status, json={"detail": "Invalid API key."}, request=httpx.Request("POST", "x")
                )
                with (
                    mock.patch("watches.services._bower_http.outbound_block_reason", return_value=None),
                    mock.patch("watches.services._bower_http.post", return_value=refusal),
                ):
                    resp = self.client.post(f"/v1/watches/{self.watch_id}/connect-bower", NEW, format="json")
                # FAILS (a 400 relaying OpenBower's words) if the saved key's refusal reads as the request's.
                self.assertEqual(resp.status_code, 409, resp.content)
                self._assert_reconnect(resp.json(), fields=["api_key"], words="didn't accept the saved API key")
                self.assertNotIn(KEY, resp.content.decode())
        self.assertFalse(WatchAction.objects.filter(kind="bower").exists())

    def test_a_blocked_openbower_address_says_reconnect_before_any_call(self) -> None:
        for query in ("", "?dry_run=true"):
            with (
                self.subTest(query=query),
                mock.patch("watches.services._bower_http.outbound_block_reason", return_value="a private address"),
                mock.patch("watches.services._bower_http.post") as post,
            ):
                resp = self.client.post(f"/v1/watches/{self.watch_id}/connect-bower{query}", NEW, format="json")
                # FAILS if the policy check is skipped before the create, the
                # preview misses it, or it's a bare 400 blaming the request.
                self.assertEqual(resp.status_code, 409, resp.content)
                body = resp.json()
                self.assertEqual((body["error"], body["fields"]), ("connection_reconnect", ["server_url", "api_key"]))
                self.assertIn("a private address", body["detail"])
                post.assert_not_called()

    def test_an_address_resolving_somewhere_blocked_at_the_create_says_reconnect(self) -> None:
        with (
            mock.patch("watches.services._bower_http.outbound_block_reason", return_value=None),
            mock.patch("watches.services._bower_http.guarded_request", side_effect=SsrfBlocked("10.0.0.1")),
        ):
            resp = self.client.post(f"/v1/watches/{self.watch_id}/connect-bower", NEW, format="json")
        # FAILS (a bare 400 blaming the request) if the pinned refusal isn't the preflight's reconnect.
        self.assertEqual(resp.status_code, 409, resp.content)
        self.assertEqual(resp.json()["error"], "connection_reconnect")
        self.assertFalse(WatchAction.objects.filter(kind="bower").exists())

    @override_settings(WEBHOOK_BLOCK_PRIVATE_IPS=True)
    def test_a_host_that_doesnt_resolve_this_moment_isnt_a_reconnect(self) -> None:
        with (
            mock.patch("common.ssrf.socket.getaddrinfo", side_effect=socket.gaierror("temporary failure")),
            mock.patch("watches.services._bower_http.post") as post,
        ):
            resp = self.client.post(f"/v1/watches/{self.watch_id}/connect-bower?dry_run=true", NEW, format="json")
        # FAILS (a 409 asking to enter the address and key again) if the preflight looks the host up.
        self.assertNotEqual(resp.status_code, 409, resp.content)
        post.assert_not_called()

    def test_a_connect_opens_the_saved_connection_once(self) -> None:
        def created(url: str, *, json: dict, **_kwargs: object) -> httpx.Response:
            return httpx.Response(201, json=_created(json["columns"]), request=httpx.Request("POST", url))

        with (
            mock.patch("watches.services._bower_http.outbound_block_reason", return_value=None),
            mock.patch("watches.services._bower_http.post", side_effect=created),
            mock.patch.object(SecretService, "open", autospec=True, side_effect=SecretService.open) as opened,
        ):
            resp = self.client.post(f"/v1/watches/{self.watch_id}/connect-bower", NEW, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        # FAILS (2) if the preflight and the create each open the vault.
        self.assertEqual(opened.call_count, 1)

    def _assert_reconnect(self, body: dict, *, fields: list[str], words: str) -> None:
        """A reconnect refusal: coded, naming the connection and what to enter
        again, its words neither a command nor a page (each client says how)."""
        self.assertEqual(
            {k: body[k] for k in ("error", "kind", "connection_id", "fields")},
            {
                "error": "connection_reconnect",
                "kind": "openbower",
                "connection_id": self.openbower.id,
                "fields": fields,
            },
        )
        self.assertIn(words, body["detail"])
        self.assertNotIn("magpie", body["detail"])
        self.assertNotIn("Settings", body["detail"])
