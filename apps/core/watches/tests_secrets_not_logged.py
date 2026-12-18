"""No secret in a log line: a send to a saved webhook whose target today's
checks refuse logs where it fails, never the URL, header values or sign-in;
and the models a target, a sign-in or any step's config is checked against
never put what was sent in an error's text (`hide_input_in_errors`), so no
log of one can carry it."""

import ulid
from django.test import SimpleTestCase, TestCase
from pydantic import ValidationError

from openmagpie_schema.watch import WatchInput, bower_connect_input_adapter, watch_action_input_adapter
from openmagpie_schema.watch_actions import LogConfig, WebhookConfig, WebhookTarget
from watches import run_messages
from watches.tests_webhook_pointer import PointerSendTests
from webhooks.services import _targets
from webhooks.testing import store_target, stored_webhook

SECRETS = ("T0K3N-PATH", "s3cret-tok", "hdr-s3cret")


class SendLogTests(TestCase):
    _run = PointerSendTests._run

    def test_a_refused_saved_target_logs_where_not_what(self) -> None:
        self.account_id = str(ulid.ulid())
        webhook = stored_webhook(account_id=self.account_id, name="Old", target={"url": "https://h.example.com/x"})
        # Saved before a check got stricter: a header value it now refuses.
        store_target(
            webhook,
            {
                "url": "https://hooks.example.com/in/T0K3N-PATH",
                "headers": {"X-Team": "café-hdr-s3cret"},
                "auth": {"kind": "bearer", "token": "s3cret-tok"},
            },
        )
        with self.assertLogs("watches", level="WARNING") as logs:
            result, _sent = self._run(str(webhook.id))
        self.assertEqual(result.error, run_messages.WEBHOOK_SAVED_INVALID)
        logged = "\n".join(logs.output)
        self.assertIn("headers.X-Team", logged)
        for secret in SECRETS:
            # FAILS if the pydantic error (its input_value) is logged.
            self.assertNotIn(secret, logged)


class ErrorTextTests(SimpleTestCase):
    def _error_text(self, validate) -> str:
        with self.assertRaises(ValidationError) as raised:
            validate()
        return str(raised.exception)

    def test_no_model_holding_a_secret_puts_its_input_in_an_error(self) -> None:
        cases = {
            "target": lambda: WebhookTarget.model_validate(
                {"url": "ftp://h/T0K3N-PATH", "headers": {"X": "caféhdr-s3cret"}, "auth": {"kind": "bearer"}}
            ),
            "auth (the service's reader)": lambda: _targets._AUTH.validate_python(
                {"kind": "bearer", "token": "s3cret-tok\x01x"}
            ),
            "auth (in a target)": lambda: WebhookTarget.model_validate(
                {"url": "https://h.example.com/x", "auth": {"kind": "bearer", "token": "s3cret-tok\x01x"}}
            ),
            "a step (the write union)": lambda: watch_action_input_adapter.validate_python(
                {"kind": "webhook", "config": {"url": "ftp://h/T0K3N-PATH", "delivery": "instant"}}
            ),
            "connect-bower (an older client's key)": lambda: bower_connect_input_adapter.validate_python(
                {"api_url": "https://o.example.com", "api_key": "s3cret-tok"}
            ),
            "webhook step": lambda: WebhookConfig.model_validate({"url": "ftp://h/T0K3N-PATH", "delivery": "instant"}),
            "any step (inherited)": lambda: LogConfig.model_validate({"prefix": ["hdr-s3cret"]}),
            # The flag is read from the outermost model, so each envelope holding steps sets it too.
            "a watch's steps (the write envelope)": lambda: WatchInput.model_validate(
                {
                    "name": "w",
                    "actions": [
                        {
                            "kind": "webhook",
                            "config": {"url": "https://h.example.com/x", "headers": {"X": "caféhdr-s3cret"}},
                        }
                    ],
                }
            ),
        }
        for name, validate in cases.items():
            with self.subTest(name):
                text = self._error_text(validate)
                for secret in SECRETS:
                    self.assertNotIn(secret, text)
