"""A webhook's `auth`: its own setting (Bearer, Basic or an API key), sent as
the header the server builds, masked on read and kept on an edit, and
refused when an older client's edit would drop it. A step without `auth`
keeps any Authorization header it saved, sent as typed."""

from django.test import SimpleTestCase, TestCase
from pydantic import ValidationError
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation
from openmagpie_schema.watch_actions import BasicAuth, WebhookConfig, WebhookTarget
from openmagpie_schema.watch_actions._secrets import REDACTED
from watches.models import WatchAction

URL = "https://hooks.example.com/in"
BEARER = {"kind": "bearer", "token": "tok"}


def _config(**fields) -> WebhookConfig:
    return WebhookConfig.model_validate({"url": URL, "delivery": "instant", **fields})


def _sent(config: WebhookConfig) -> dict[str, str]:
    """The headers a send of `config` carries: through its own target."""
    target = config.own_target()
    assert target is not None
    return target.sent_headers(b"")


class AuthConfigTests(SimpleTestCase):
    def test_each_kind_sends_its_header(self) -> None:
        self.assertEqual(_sent(_config(auth=BEARER)), {"Authorization": "Bearer tok"})
        basic = {"kind": "basic", "username": "ops", "password": "pw"}
        self.assertEqual(_sent(_config(auth=basic)), {"Authorization": "Basic b3BzOnB3"})
        key = {"kind": "api_key", "header": "X-API-Key", "key": "k1"}
        self.assertEqual(_sent(_config(auth=key, headers={"X-Team": "h"})), {"X-Team": "h", "X-API-Key": "k1"})

    def test_masked_on_read_and_kept_when_sent_back_masked(self) -> None:
        saved = _config(auth=BEARER)
        self.assertEqual(saved.redacted_dump()["auth"], {"kind": "bearer", "token": REDACTED})
        self.assertIsNone(_config().redacted_dump()["auth"])
        masked = _config(auth={"kind": "bearer", "token": REDACTED})
        self.assertEqual(_sent(masked.merge_preserving(saved)), {"Authorization": "Bearer tok"})
        self.assertTrue(masked.has_masked_secret())
        with self.assertRaises(ValueError):
            masked.merge_preserving(_config())
        # A masked password can't take a saved token: a different kind.
        with self.assertRaises(ValueError):
            _config(auth={"kind": "basic", "username": "ops", "password": REDACTED}).merge_preserving(saved)

    def test_a_masked_secret_stays_with_its_host(self) -> None:
        # Someone who never saw the token can't point it at their own host.
        saved = _config(auth=BEARER, headers={"X-Team": "h"})
        masked = {"kind": "bearer", "token": REDACTED}
        elsewhere = WebhookConfig.model_validate(
            {"url": "https://evil.example.net/in", "delivery": "instant", "auth": masked}
        )
        with self.assertRaisesRegex(ValueError, "changed where it sends"):
            elsewhere.merge_preserving(saved)
        header = _config(headers={"X-Team": REDACTED}).model_copy(update={"url": "https://evil.example.net/in"})
        with self.assertRaisesRegex(ValueError, "changed where it sends"):
            header.merge_preserving(saved)
        # The same host, another path: kept.
        moved_path = _config(auth=masked).model_copy(update={"url": "https://hooks.example.com/other"})
        self.assertEqual(_sent(moved_path.merge_preserving(saved)), {"Authorization": "Bearer tok"})
        # Typed again, it goes anywhere.
        retyped = elsewhere.model_copy(update={"auth": _config(auth=BEARER).auth})
        self.assertEqual(retyped.merge_preserving(saved).url, "https://evil.example.net/in")

    def test_a_masked_secret_isnt_sent_over_plain_http(self) -> None:
        # The same host over http is somewhere else: the token would go out in clear text.
        downgraded = _config(auth={"kind": "bearer", "token": REDACTED}).model_copy(
            update={"url": "http://hooks.example.com/in"}
        )
        with self.assertRaisesRegex(ValueError, "changed where it sends"):
            downgraded.merge_preserving(_config(auth=BEARER))
        # A default port written out is the same place.
        explicit = _config(auth={"kind": "bearer", "token": REDACTED}).model_copy(
            update={"url": "https://hooks.example.com:443/in"}
        )
        self.assertEqual(_sent(explicit.merge_preserving(_config(auth=BEARER))), {"Authorization": "Bearer tok"})

    def test_a_header_is_checked_as_it_will_be_sent(self) -> None:
        cases = (
            ({"X-Team": "caf\u00e9"}, "headers.X-Team", "plain ASCII"),
            ({"X-Team": "a\x00b"}, "headers.X-Team", "control character"),
            ({"X-Team": " "}, "headers.X-Team", "empty"),
            ({"X Team": "h"}, "headers", "can't have spaces"),
        )
        for headers, path, message in cases:
            with self.subTest(headers=headers), self.assertRaises(ValidationError) as caught:
                _config(headers=headers)
            [error] = caught.exception.errors()
            self.assertEqual((".".join(map(str, error["loc"])), message in error["msg"]), (path, True))
        self.assertEqual(_config(headers={"X-Team": " hiring "}).headers, {"X-Team": "hiring"})
        with self.assertRaises(ValidationError):
            _config(url="https://hooks.example.com/in\x00")

    def test_every_step_config_built_on_the_target_keeps_its_auth_from_older_clients(self) -> None:
        # Declared by the piece that owns `auth`, so each step config gets it.
        self.assertIn("auth", WebhookTarget.KEPT_WHEN_SAVED)
        self.assertLessEqual(WebhookTarget.KEPT_WHEN_SAVED.items(), WebhookConfig.KEPT_WHEN_SAVED.items())

    def test_a_field_a_later_release_adds_is_ignored(self) -> None:
        # An older CLI reads a newer server's auth without failing the watch.
        auth = _config(auth={**BEARER, "added_later": "x"}).auth
        assert auth is not None
        self.assertNotIn("added_later", auth.model_dump())

    def test_refuses_what_it_cant_send(self) -> None:
        refused = [
            {"auth": {"kind": "bearer", "token": " "}},
            {"auth": {"kind": "bearer", "token": "tok\r\nX-Evil: 1"}},
            # Sent as it is in a header, which carries only ASCII.
            {"auth": {"kind": "bearer", "token": "tökén"}},
            {"auth": {"kind": "api_key", "header": "X-Key", "key": "clé"}},
            # Bearer is added when it's sent: pasted with it, it would be twice.
            {"auth": {"kind": "bearer", "token": "Bearer tok"}},
            {"auth": {"kind": "basic", "username": "ops", "password": "   "}},
            # A header that shapes the request itself would break or redirect it.
            {"auth": {"kind": "api_key", "header": "Content-Length", "key": "k"}},
            {"auth": {"kind": "basic", "username": "a:b", "password": "pw"}},
            {"auth": {"kind": "api_key", "header": "X Key", "key": "k"}},
            {"auth": BEARER, "headers": {"authorization": "Basic x"}},
            {"auth": {"kind": "api_key", "header": "X-Key", "key": "k"}, "headers": {"x-key": "other"}},
        ]
        for fields in refused:
            with self.subTest(fields=fields), self.assertRaises(ValidationError) as caught:
                _config(**fields)
            self.assertNotIn("X-Evil", str(caught.exception))
        # A password's spaces are its own; Basic encodes any text.
        basic = _config(auth={"kind": "basic", "username": "öps", "password": " pw "}).auth
        assert isinstance(basic, BasicAuth)
        self.assertEqual(basic.password, " pw ")
        # Without `auth`, an Authorization header is still the caller's own.
        self.assertEqual(_sent(_config(headers={"Authorization": "x"})), {"Authorization": "x"})


class AuthOutdatedClientTests(TestCase):
    """A client older than `auth` can't see it, so its save leaves the key
    out: refused, never the auth dropped. Current clients send `auth: null`
    to clear it."""

    def setUp(self) -> None:
        user = SignupOperation(email="webhookauth@example.com", password="Str0ng-Passw0rd!").run()
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        step = {"kind": "webhook", "config": {"url": URL, "delivery": "instant", "fields": {}, "auth": BEARER}}
        watch = self.client.post("/v1/watches", {"name": "w", "feed_ids": [], "actions": [step]}, format="json")
        self.assertEqual(watch.status_code, 201, watch.content)
        self.watch_id = watch.json()["id"]
        self.step_id = watch.json()["actions"][0]["id"]

    def _step(self, config: dict) -> dict:
        return {"kind": "webhook", "config": {"url": URL, "delivery": "instant", "fields": {}, **config}}

    def _edit(self, config: dict):
        return self.client.put(f"/v1/actions/{self.step_id}", self._step(config), format="json")

    def test_an_edit_without_the_saved_auth_is_refused(self) -> None:
        refused = self._edit({})
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertEqual(refused.json()["error"], "client_outdated")
        self.assertEqual(
            refused.json()["detail"],
            "This step leaves out its saved `auth`. Send it back to keep it, or `auth: null` to remove it. "
            "If your magpie doesn't show `auth`, upgrade it.",
        )

    def test_a_whole_watch_save_without_the_saved_auth_is_refused(self) -> None:
        body = {"name": "w", "feed_ids": [], "actions": [{**self._step({}), "id": self.step_id}]}
        for path in (f"/v1/watches/{self.watch_id}", f"/v1/watches/{self.watch_id}?dry_run=true"):
            with self.subTest(path=path):
                refused = self.client.put(path, body, format="json")
                self.assertEqual(refused.status_code, 400, refused.content)
                self.assertEqual(refused.json()["error"], "client_outdated")

    def test_sent_back_masked_it_is_kept_and_null_clears_it(self) -> None:
        self.assertEqual(self._edit({"auth": {"kind": "bearer", "token": REDACTED}}).status_code, 200)
        self.assertEqual(WatchAction.objects.get(id=self.step_id).config["auth"], BEARER)
        self.assertEqual(self._edit({"auth": None}).status_code, 200)
        self.assertIsNone(WatchAction.objects.get(id=self.step_id).config.get("auth"))

    def test_a_refused_auth_names_its_box(self) -> None:
        # The kind is in the path (`auth.<kind>.<field>`), which the web maps.
        bad = self._edit({"auth": {"kind": "basic", "username": "a:b", "password": "pw"}})
        self.assertEqual(bad.status_code, 400, bad.content)
        self.assertIn("auth.basic.username", bad.json()["config"])
        # Its header kept in `headers` too: refused under `auth`.
        both = self._edit({"auth": BEARER, "headers": {"authorization": "x"}})
        self.assertEqual(both.status_code, 400, both.content)
        self.assertEqual(
            both.json()["config"]["auth"],
            ["`headers` has an Authorization header, which `auth` sets: remove one"],
        )

    def test_a_secret_that_cant_be_kept_is_refused_under_its_box(self) -> None:
        # A masked password where a token is saved: nothing behind it.
        switched = self._edit({"auth": {"kind": "basic", "username": "ops", "password": REDACTED}})
        self.assertEqual(switched.status_code, 400, switched.content)
        self.assertEqual(switched.json()["config"], {"auth.basic.password": ["the password can't be ***"]})
        # The saved token left masked while the URL moves to another host.
        moved = self.client.put(
            f"/v1/actions/{self.step_id}",
            {
                "kind": "webhook",
                "config": {
                    "url": "https://elsewhere.example.net/in",
                    "delivery": "instant",
                    "fields": {},
                    "auth": {"kind": "bearer", "token": REDACTED},
                },
            },
            format="json",
        )
        self.assertEqual(moved.status_code, 400, moved.content)
        self.assertEqual(
            moved.json()["config"], {"auth.bearer.token": ["the URL changed where it sends: enter the token again"]}
        )

    def test_a_new_step_with_a_masked_secret_is_refused(self) -> None:
        step = self._step({"auth": {"kind": "bearer", "token": REDACTED}})
        refused = self.client.post("/v1/watches", {"name": "w2", "feed_ids": [], "actions": [step]}, format="json")
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertIn("masked secret", str(refused.json()))
