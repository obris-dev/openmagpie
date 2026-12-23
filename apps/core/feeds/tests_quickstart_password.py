"""quickstart_password: exits 3 and prints the email while the quickstart's login
has its example password; 0 when there's no such login or it was changed."""

import os
from io import StringIO
from unittest import mock

from django.contrib.auth.hashers import PBKDF2PasswordHasher
from django.core.management import call_command
from django.test import TestCase

from accounts.services import UserService
from common.commands import CHECK_HOLDS_EXIT_CODE
from feeds.constants import QUICKSTART_EMAIL, QUICKSTART_PASSWORD


class QuickstartPasswordTests(TestCase):
    def test_no_such_login_exits_0(self) -> None:
        UserService.Global.create(email="owner@example.com", password=QUICKSTART_PASSWORD)
        call_command("quickstart_password")

    def test_a_changed_password_exits_0(self) -> None:
        UserService.Global.create(email=QUICKSTART_EMAIL, password="Plum-Harbor-Lantern-42")
        call_command("quickstart_password")

    def test_the_example_password_exits_3_and_prints_the_email(self) -> None:
        UserService.Global.create(email=QUICKSTART_EMAIL, password=QUICKSTART_PASSWORD)
        out = StringIO()
        with self.assertRaises(SystemExit) as raised:
            call_command("quickstart_password", stdout=out)
        self.assertEqual(raised.exception.code, CHECK_HOLDS_EXIT_CODE)
        self.assertEqual(out.getvalue().strip(), QUICKSTART_EMAIL)

    def test_the_seed_email_is_the_login_checked(self) -> None:
        UserService.Global.create(email="me@example.com", password=QUICKSTART_PASSWORD)
        out = StringIO()
        with mock.patch.dict(os.environ, {"SEED_EMAIL": "Me@Example.com"}), self.assertRaises(SystemExit) as raised:
            call_command("quickstart_password", stdout=out)
        self.assertEqual(raised.exception.code, CHECK_HOLDS_EXIT_CODE)
        self.assertEqual(out.getvalue().strip(), "me@example.com")

    def test_an_older_hash_is_left_as_it_was(self) -> None:
        user = UserService.Global.create(email=QUICKSTART_EMAIL, password="unused")
        older = PBKDF2PasswordHasher().encode(QUICKSTART_PASSWORD, "saltsalt", iterations=1)
        user.password = older
        user.save(update_fields=["password"])
        with self.assertRaises(SystemExit):
            call_command("quickstart_password")
        user.refresh_from_db()
        self.assertEqual(user.password, older)
