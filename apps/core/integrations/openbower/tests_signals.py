"""`OpenBowerSignalService`: bound to one account."""

from django.test import SimpleTestCase

from integrations.openbower.services.signals import OpenBowerSignalService


class SignalServiceScopeTests(SimpleTestCase):
    def test_it_needs_an_account(self) -> None:
        # FAILS (a service whose scope fails later, in a lazy lookup) without the guard.
        with self.assertRaises(ValueError):
            OpenBowerSignalService(account_id="")
