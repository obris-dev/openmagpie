"""accounts_exist: exits 3 when the server has an account, 0 when it has none."""

from django.core.management import call_command
from django.test import TestCase

from accounts.services import UserService
from common.commands import CHECK_HOLDS_EXIT_CODE


class AccountsExistTests(TestCase):
    def test_none_exits_0(self) -> None:
        call_command("accounts_exist")

    def test_one_exits_3(self) -> None:
        UserService.Global.create(email="owner@example.com", password="Plum-Harbor-Lantern-42")
        with self.assertRaises(SystemExit) as raised:
            call_command("accounts_exist")
        self.assertEqual(raised.exception.code, CHECK_HOLDS_EXIT_CODE)
