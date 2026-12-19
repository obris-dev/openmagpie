"""`SignalPush`: where a target's push goes, and what a refused push's
status means. A saved signal's URL (from the vault; gone, unreadable or
invalid) is run end to end through the step in `watches.tests_bower_pointer`."""

from typing import Any, cast

from django.test import SimpleTestCase

from integrations.openbower.services.signal_push import PushRefusal, SignalPush, WebhookUrlTarget


class SignalPushUrlTests(SimpleTestCase):
    def test_a_url_given_as_is_is_pushed_to_without_a_lookup(self) -> None:
        url = "https://x.example/v1/signals/a/ingest/t"
        self.assertEqual(SignalPush(account_id="acct").url(WebhookUrlTarget(url)), url)

    def test_a_target_of_no_known_kind_fails_loudly(self) -> None:
        with self.assertRaises(AssertionError):
            SignalPush(account_id="acct").url(cast(Any, object()))


class PushRefusalTests(SimpleTestCase):
    def test_a_status_says_whether_the_url_or_the_rows_were_refused(self) -> None:
        for status in (401, 403, 404):
            self.assertIs(SignalPush.refusal(status), PushRefusal.URL_REFUSED)
        for status in (400, 409, 413, 422):
            self.assertIs(SignalPush.refusal(status), PushRefusal.ROWS_REFUSED)
