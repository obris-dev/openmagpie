"""Mint / revoke OAuth Toolkit token pairs for our own auth endpoints.

We don't use OAuth Toolkit's grant flows directly, signup/login mint tokens
inline against a single bootstrap `Application` ("magpie-cli"). Toolkit's
HTTP surface (`/oauth/*`) is intentionally NOT mounted in `conf/urls.py`
because exposing it would let anyone POST a password / client_credentials
grant and bypass our login/audit pipeline. Only the Toolkit models are in
play here, as a typed storage layer for the tokens.

`TokenService.Global.mint_pair(user)` is the single seam: signup, login,
refresh and device-flow completion all funnel through it so the token shape
stays identical across surfaces. These are system-level operations (the
session credential is user-scoped, not account-scoped), so they live under
`Global`, paralleling `CliTokenService`.
"""

import secrets
import uuid
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from oauth2_provider.models import (
    AccessToken,
    Application,
    RefreshToken,
    get_application_model,
)

from common.locks import refresh_token_lock

from ..constants import AuthErrorCode

CLI_APPLICATION_NAME = "magpie-cli"

DEFAULT_ACCESS_TTL_SECONDS = 3600

# How long a rotated-away pair stays usable: requests already in flight with the
# old access token still land, and the old refresh token presented again (a
# second tab or request that raced the rotation) is answered "in flight"
# rather than treated as a replay.
ROTATION_GRACE_SECONDS = 30


def _access_ttl_seconds() -> int:
    return int(settings.OAUTH2_PROVIDER.get("ACCESS_TOKEN_EXPIRES_SECONDS", DEFAULT_ACCESS_TTL_SECONDS))


def refresh_ttl_seconds() -> int:
    """How long a refresh token stays usable after it is issued. Rotation issues
    a new one, so the window restarts on every refresh; the browser's refresh
    cookie lives exactly this long too."""
    return int(settings.OAUTH2_PROVIDER["REFRESH_TOKEN_EXPIRE_SECONDS"])


def get_cli_application() -> Application:
    """Return the singleton CLI `Application` row.

    Raises `Application.DoesNotExist` if not bootstrapped, callers should
    have run `manage.py bootstrap_oauth_app` (or `make local-migrate`) first.
    """
    AppModel = get_application_model()
    return AppModel.objects.get(name=CLI_APPLICATION_NAME)


class RefreshRefused(Exception):
    """Why a refresh token can't be rotated: the wire `code` and `detail` the
    caller returns. Callers map the subclass to a status."""

    def __init__(self, code: AuthErrorCode, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


class RefreshInFlight(RefreshRefused):
    """The token is mid-rotation or was rotated moments ago: retryable, and the
    session is intact (the winning rotation holds the new pair)."""


class RefreshTokenDead(RefreshRefused):
    """The token is unknown, revoked, or expired: the session is over."""


def _refused_rotated(rt: RefreshToken, now: datetime) -> RefreshRefused:
    """A revoked token presented again. It raced a rotation (retryable, keep the
    session) only if it was revoked within the grace window AND its family
    still has a live successor; otherwise it is a replay, or its session was
    logged out or revoked as a whole."""
    recent = rt.revoked is not None and now - rt.revoked <= timedelta(seconds=ROTATION_GRACE_SECONDS)
    succeeded = RefreshToken.objects.filter(token_family=rt.token_family, revoked__isnull=True).exists()
    if recent and succeeded:
        return RefreshInFlight(AuthErrorCode.REFRESH_IN_FLIGHT, "this refresh token was just rotated")
    return RefreshTokenDead(AuthErrorCode.REVOKED_REFRESH_TOKEN, "refresh token has been revoked")


class TokenService:
    """OAuth session token-pair lifecycle (browser cookie + CLI bearer).

    All system-level (the credential is user-scoped, not account-scoped),
    so under `Global`. Mirrors `CliTokenService`."""

    class Global:
        @staticmethod
        @transaction.atomic
        def revoke(token_value: str) -> None:
            """Revoke the named access token + its refresh-token pair.

            No-op if the token doesn't exist or is already revoked. Called
            from the logout views so a CLI logout (or a logged-out browser)
            actually invalidates the credentials server-side, not just
            locally.

            Atomic + row-locked: two concurrent logouts for the same token
            (a user clicking logout twice, or a parallel CLI revoke +
            browser logout) would otherwise race on "is the refresh already
            revoked" and one could try to revoke after the other had deleted
            the access row, producing an inconsistent half-state. The
            `select_for_update` serializes them; the second caller sees the
            access row gone and no-ops cleanly.
            """
            try:
                access = AccessToken.objects.select_for_update().get(token=token_value)
            except AccessToken.DoesNotExist:
                return
            try:
                refresh = RefreshToken.objects.select_for_update().get(access_token=access)
            except RefreshToken.DoesNotExist:
                refresh = None
            if refresh is not None and refresh.revoked is None:
                refresh.revoke()
            access.delete()

        @staticmethod
        def mint_pair(user, family: uuid.UUID | None = None) -> tuple[AccessToken, RefreshToken, int]:
            """Create a fresh (access, refresh) pair against the CLI application.

            `family` ties a rotated pair to the session it continues; a sign-in
            (no family) starts a new one. Returns the two Toolkit rows plus
            `expires_in` seconds, sufficient to build the response body the web
            + CLI clients expect.
            """
            application = get_cli_application()
            ttl = _access_ttl_seconds()
            now = timezone.now()

            access = AccessToken.objects.create(
                user=user,
                application=application,
                token=secrets.token_urlsafe(48),
                expires=now + timedelta(seconds=ttl),
                scope=" ".join(settings.OAUTH2_PROVIDER.get("DEFAULT_SCOPES", ["read", "write"])),
            )
            refresh = RefreshToken.objects.create(
                user=user,
                application=application,
                token=secrets.token_urlsafe(48),
                access_token=access,
                token_family=family or uuid.uuid4(),
            )
            return access, refresh, ttl

        @classmethod
        def rotate(cls, refresh_token: str) -> tuple[AccessToken, RefreshToken, int]:
            """Revoke `refresh_token` and mint its replacement pair, the one
            rotation path for the CLI's bearer refresh and the browser's cookie
            refresh. Raises RefreshRefused.

            The try-lock fails a concurrent rotation of the same token fast; the
            conditional revoke inside the transaction is what guarantees one
            mint per token even if the lock is lost. The old access token is cut
            to ROTATION_GRACE_SECONDS rather than deleted, so requests already
            in flight with it still land. Revoke + mint are atomic so a failure
            midway can't leave the user revoked with nothing re-issued. The new
            pair joins the old one's family; replaying a rotated-away token after
            the grace window revokes the whole family (reuse detection)."""
            with refresh_token_lock(refresh_token) as acquired:
                if not acquired:
                    raise RefreshInFlight(
                        AuthErrorCode.REFRESH_IN_FLIGHT, "another refresh is in flight for this token"
                    )
                try:
                    rt = RefreshToken.objects.select_related("user").get(token=refresh_token)
                except RefreshToken.DoesNotExist:
                    raise RefreshTokenDead(AuthErrorCode.INVALID_REFRESH_TOKEN, "refresh token is unknown") from None
                now = timezone.now()
                # Before the grace logic: an expired token is dead even if it
                # was rotated moments ago.
                if rt.created + timedelta(seconds=refresh_ttl_seconds()) <= now:
                    raise RefreshTokenDead(AuthErrorCode.EXPIRED_REFRESH_TOKEN, "refresh token expired; sign in again")
                grace_end = now + timedelta(seconds=ROTATION_GRACE_SECONDS)
                with transaction.atomic():
                    # The claim is the fence, not the cache lock: only the
                    # request whose update flips `revoked` mints a pair.
                    claimed = RefreshToken.objects.filter(pk=rt.pk, revoked__isnull=True).update(revoked=now)
                    if claimed:
                        AccessToken.objects.filter(refresh_token=rt, expires__gt=grace_end).update(expires=grace_end)
                        return cls.mint_pair(rt.user, family=rt.token_family)
                rt.refresh_from_db(fields=["revoked"])
                refusal = _refused_rotated(rt, now)
                if isinstance(refusal, RefreshTokenDead):
                    # A rotated-away token replayed outside the grace window:
                    # someone holds a copy, so end every session descended from
                    # it, whoever is using it now.
                    cls.revoke_family(rt.token_family)
                raise refusal

        @staticmethod
        @transaction.atomic
        def revoke_family(family: uuid.UUID) -> None:
            """Revoke every refresh token in a session's rotation chain and
            delete all of its access tokens, so each holder is signed out.

            Every refresh token has a family (migration 0003 backfilled the old
            ones; `mint_pair` sets one on every new row). A None here would read
            as `IS NULL` and sign out every family-less session, so it refuses."""
            if family is None:
                raise ValueError("revoke_family needs a family; got None")
            # Lock the family first, then act. A rotation of a member that is
            # mid-commit holds that row, so this waits for it; the statements
            # after it start fresh snapshots that include its new successor. A
            # rotation that starts later blocks on these locks, then finds its
            # token revoked and refuses. Acting in one statement instead would
            # miss a successor committed after that statement began.
            list(RefreshToken.objects.select_for_update().filter(token_family=family).values_list("pk", flat=True))
            RefreshToken.objects.filter(token_family=family, revoked__isnull=True).update(revoked=timezone.now())
            AccessToken.objects.filter(refresh_token__token_family=family).delete()

        @staticmethod
        def revoke_refresh(refresh_token: str) -> None:
            """Revoke a refresh token (and the access token it pairs with), for
            a logout whose access cookie already expired. No-op when unknown."""
            rt = RefreshToken.objects.filter(token=refresh_token, revoked__isnull=True).first()
            if rt is not None:
                rt.revoke()
