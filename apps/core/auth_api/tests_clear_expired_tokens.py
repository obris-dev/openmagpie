"""`clear_expired_tokens`: dead tokens go, live sessions stay."""

from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from oauth2_provider.models import AccessToken, RefreshToken

from accounts.models.user import User
from auth_api.operations.signup import SignupOperation
from auth_api.services.tokens import TokenService, refresh_ttl_seconds


class ClearExpiredTokensTests(TestCase):
    def setUp(self) -> None:
        call_command("bootstrap_oauth_app", stdout=StringIO())
        SignupOperation(email="sweep@example.com", password="Str0ng-Passw0rd!").run()
        self.user = User.objects.get(email="sweep@example.com")

    def _sweep(self) -> None:
        call_command("clear_expired_tokens", stdout=StringIO())

    def test_a_live_session_survives(self) -> None:
        access, refresh, _ = TokenService.Global.mint_pair(self.user)

        self._sweep()

        self.assertTrue(RefreshToken.objects.filter(pk=refresh.pk).exists())
        self.assertTrue(AccessToken.objects.filter(pk=access.pk).exists())

    def test_a_recently_rotated_token_is_kept_for_reuse_detection(self) -> None:
        _, old, _ = TokenService.Global.mint_pair(self.user)
        TokenService.Global.rotate(old.token)

        self._sweep()

        self.assertTrue(RefreshToken.objects.filter(pk=old.pk).exists())

    def test_a_token_revoked_longer_than_the_refresh_lifetime_is_deleted(self) -> None:
        access, refresh, _ = TokenService.Global.mint_pair(self.user)
        long_ago = timezone.now() - timedelta(seconds=refresh_ttl_seconds() + 60)
        RefreshToken.objects.filter(pk=refresh.pk).update(revoked=long_ago)
        AccessToken.objects.filter(pk=access.pk).update(expires=long_ago)

        self._sweep()

        self.assertFalse(RefreshToken.objects.filter(pk=refresh.pk).exists())
        self.assertFalse(AccessToken.objects.filter(pk=access.pk).exists())

    def test_an_unrotated_session_past_its_lifetime_is_deleted(self) -> None:
        access, refresh, _ = TokenService.Global.mint_pair(self.user)
        long_ago = timezone.now() - timedelta(seconds=refresh_ttl_seconds() + 60)
        AccessToken.objects.filter(pk=access.pk).update(expires=long_ago)

        self._sweep()

        self.assertFalse(RefreshToken.objects.filter(pk=refresh.pk).exists())
