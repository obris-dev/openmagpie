"""`revoke_family` racing a rotation of the same family.

A theft response must not leave a working session behind. The case that can:
a rotation of the family's live token has claimed it and inserted its successor
but not committed yet, while `revoke_family` runs. The successor isn't in the
snapshot of a statement that started before the commit, so revoking "every
unrevoked token in the family" in one statement misses it.

A `TransactionTestCase`, not `TestCase`: the rotation has to hold its
transaction open on a second connection (a thread) while the revoke runs.
"""

import threading
import time
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.db import connection, transaction
from django.test import TransactionTestCase
from oauth2_provider.models import AccessToken, RefreshToken

from auth_api.operations.signup import SignupOperation
from auth_api.services.tokens import RefreshRefused, TokenService

_WAIT_S = 10


def _in_thread(fn, errors: list[BaseException]) -> threading.Thread:
    def run() -> None:
        try:
            fn()
        except BaseException as exc:  # surfaced by the test, not swallowed
            errors.append(exc)
        finally:
            connection.close()

    thread = threading.Thread(target=run)
    thread.start()
    return thread


def _waiting_on_a_lock() -> bool:
    """True once some other connection in this database waits on a row lock."""
    with connection.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM pg_stat_activity "
            "WHERE datname = current_database() AND pid <> pg_backend_pid() AND wait_event_type = 'Lock'"
        )
        return cur.fetchone()[0] > 0


class RevokeFamilyRaceTests(TransactionTestCase):
    def setUp(self) -> None:
        call_command("bootstrap_oauth_app", stdout=StringIO())
        self.user = SignupOperation(email="race@example.com", password="Str0ng-Passw0rd!").run()

    def test_a_rotation_committing_mid_revoke_leaves_nothing_alive(self) -> None:
        _, live, _ = TokenService.Global.mint_pair(self.user)
        family = live.token_family
        minted = threading.Event()
        release = threading.Event()
        original_mint = TokenService.Global.mint_pair

        def mint_then_hold(user, family=None):
            pair = original_mint(user, family=family)
            minted.set()
            # Hold the rotation's transaction open: successor inserted, not committed.
            release.wait(_WAIT_S)
            return pair

        errors: list[BaseException] = []
        with mock.patch.object(TokenService.Global, "mint_pair", staticmethod(mint_then_hold)):
            try:
                rotation = _in_thread(lambda: TokenService.Global.rotate(live.token), errors)
                self.assertTrue(minted.wait(_WAIT_S), "the rotation never reached its mint")
                revoke = _in_thread(lambda: TokenService.Global.revoke_family(family), errors)
                deadline = time.monotonic() + _WAIT_S
                while not _waiting_on_a_lock() and time.monotonic() < deadline:
                    time.sleep(0.05)
                release.set()
                rotation.join(_WAIT_S)
                revoke.join(_WAIT_S)
            finally:
                release.set()

        self.assertEqual(errors, [])
        self.assertEqual(RefreshToken.objects.filter(token_family=family).count(), 2)
        self.assertFalse(RefreshToken.objects.filter(token_family=family, revoked__isnull=True).exists())
        self.assertFalse(AccessToken.objects.filter(refresh_token__token_family=family).exists())

    def test_a_rotation_starting_mid_revoke_waits_then_refuses(self) -> None:
        _, live, _ = TokenService.Global.mint_pair(self.user)
        family = live.token_family
        locked = threading.Event()
        release = threading.Event()
        errors: list[BaseException] = []

        def revoke_holding_the_lock() -> None:
            with transaction.atomic():
                list(RefreshToken.objects.select_for_update().filter(token_family=family))
                locked.set()
                release.wait(_WAIT_S)
                TokenService.Global.revoke_family(family)

        revoke = _in_thread(revoke_holding_the_lock, errors)
        try:
            self.assertTrue(locked.wait(_WAIT_S), "the revoke never took the family lock")
            rotation = _in_thread(lambda: TokenService.Global.rotate(live.token), errors)
            deadline = time.monotonic() + _WAIT_S
            while not _waiting_on_a_lock() and time.monotonic() < deadline:
                time.sleep(0.05)
        finally:
            release.set()
        revoke.join(_WAIT_S)
        rotation.join(_WAIT_S)

        self.assertFalse(revoke.is_alive() or rotation.is_alive(), "a thread is stuck: deadlock")
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], RefreshRefused)
        self.assertEqual(RefreshToken.objects.filter(token_family=family).count(), 1)
        self.assertFalse(RefreshToken.objects.filter(token_family=family, revoked__isnull=True).exists())
