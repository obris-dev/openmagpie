"""What a refused sign-up, sign-in or device approval says: a code, plain
words (a sentence saying what to do), and the field it's about when it has
one, so the web shows it under that field."""

from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from auth_api.operations.signup import SignupOperation

PASSWORD = "Str0ng-Passw0rd!"


class AuthRefusalTests(TestCase):
    def setUp(self) -> None:
        # The OAuth application a sign-in's tokens are minted against.
        call_command("bootstrap_oauth_app", stdout=StringIO())
        self.user = SignupOperation(email="taken@example.com", password=PASSWORD).run()
        self.client = APIClient()

    def test_an_email_in_use_names_the_email_field(self) -> None:
        resp = self.client.post("/v1/auth/signup", {"email": "taken@example.com", "password": PASSWORD}, format="json")
        self.assertEqual(resp.status_code, 409, resp.content)
        words = "An account with this email already exists. Sign in instead."
        self.assertEqual(resp.json(), {"error": "email_taken", "detail": words, "email": [words]})

    def test_wrong_credentials_say_so_in_a_sentence(self) -> None:
        resp = self.client.post("/v1/auth/login", {"email": "taken@example.com", "password": "wrong"}, format="json")
        self.assertEqual(resp.status_code, 401, resp.content)
        self.assertEqual(resp.json()["detail"], "The email or password is incorrect.")

    def test_approving_a_device_sign_in_twice_says_it_was_approved(self) -> None:
        started = self.client.post("/v1/auth/device-sessions", {}, format="json").json()
        approver = APIClient()
        approver.force_authenticate(user=self.user)
        complete = f"/v1/auth/device-sessions/{started['session_id']}/complete"
        first = approver.post(complete, {"user_code": started["user_code"]}, format="json")
        self.assertEqual(first.status_code, 200, first.content)
        again = approver.post(complete, {"user_code": started["user_code"]}, format="json")
        self.assertEqual(again.status_code, 409, again.content)
        self.assertEqual(
            again.json(),
            {"error": "already_completed", "detail": "This sign-in was already approved. Go back to your terminal."},
        )
