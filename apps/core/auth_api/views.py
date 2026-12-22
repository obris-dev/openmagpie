"""HTTP entry points for signup / login / logout / me / tokens.

Surface split:
  - signup / login / session/refresh / session/logout / me, BROWSER.
    Cookie-based auth lifecycle: an access cookie for requests and a refresh
    cookie that `session/refresh` rotates once the access token lapses.
    `session/logout` revokes both.
  - tokens/refresh / tokens/revoke, CLI. Stateless Bearer rotation +
    revocation; the bearer equivalent of "log out". No cookies touched.
  - device-sessions/*, the CLI ↔ browser handshake (see device_sessions.py).

Auth: APIViews use the project-wide authentication classes registered in
REST_FRAMEWORK settings, except signup, login, session refresh and logout
(and device-session create), which set `authentication_classes = []` so a
dead session cookie can't turn them into a 401; refresh and logout run the
cookie Origin check themselves. Permission gating is per-view:
`IsAuthenticated` where a user is required, `AccountsOffered` on every way to
obtain or extend a session (signup, login, both refreshes, minting a CLI
token; a hosted deployment refuses them), and an empty list on the other
public endpoints.
"""

from __future__ import annotations

from typing import cast

from django.contrib.auth import authenticate
from django.db import transaction
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models.user import User
from accounts.services import UserService

from .auth_backends import extract_request_token
from .authentication import enforce_cookie_origin, request_is_cli_token
from .constants import AuthErrorCode, error_body
from .cookies import access_cookie, delete_session_cookies, refresh_cookie, set_session_cookies
from .operations import EmailAlreadyExists, SignupOperation
from .permissions import AccountsOffered
from .serializers import (
    CliTokenCreateSerializer,
    CliTokenSerializer,
    LoginSerializer,
    RefreshSerializer,
    SignupSerializer,
    TokenPairSerializer,
    auth_user_wire,
)
from .services.cli_tokens import CliTokenService
from .services.tokens import RefreshInFlight, RefreshRefused, TokenService


def _err(code: AuthErrorCode, detail: str, status_code: int) -> Response:
    return Response(error_body(code, detail), status=status_code)


EMAIL_TAKEN_WORDS = "An account with this email already exists. Sign in instead."


def _email_taken() -> Response:
    """Sign-up's 409 for an email already in use: the code and words every
    client reads, and the same words under `email`, the field it's about
    (the sign-up form shows them there)."""
    body = {**error_body(AuthErrorCode.EMAIL_TAKEN, EMAIL_TAKEN_WORDS), "email": [EMAIL_TAKEN_WORDS]}
    return Response(body, status=status.HTTP_409_CONFLICT)


def _refusal(refused: RefreshRefused) -> Response:
    """A refused rotation on the wire: 409 when it is retryable (the session is
    intact), 401 when the token is dead."""
    status_code = status.HTTP_409_CONFLICT if isinstance(refused, RefreshInFlight) else status.HTTP_401_UNAUTHORIZED
    return _err(refused.code, refused.detail, status_code)


def _browser_auth_response(user: User, *, status_code: int = status.HTTP_200_OK) -> Response:
    """Mint a fresh token pair, return `{user}` + both session cookies.

    Neither token is in the body: both ride HttpOnly cookies, so page script
    never holds rotation material.
    """
    access, refresh, ttl = TokenService.Global.mint_pair(user)
    return _session_response(user, access.token, ttl, refresh.token, status_code=status_code)


def _session_response(
    user: User, access_token: str, ttl: int, refresh_token: str, *, status_code: int = status.HTTP_200_OK
) -> Response:
    response = Response({"user": auth_user_wire(user).model_dump(mode="json")}, status=status_code)
    set_session_cookies(response, access_token, ttl, refresh_token)
    return response


class SignupView(APIView):
    """POST /v1/auth/signup, create user + sign in via cookie."""

    # No authentication: this view never reads request.user, and a dead
    # session cookie must not turn a sign-in into a 401.
    authentication_classes: list = []
    permission_classes = [AccountsOffered]

    def post(self, request):
        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        password = serializer.validated_data["password"]

        # Optimistic pre-check for the common "email already used" case;
        # the IntegrityError translation below closes the race window
        # where two concurrent signups both pass this check before either
        # commits.
        if UserService.Global.email_exists(email):
            return _email_taken()

        # Wrap the User+Account+UserProfile creation AND the token mint
        # in one transaction so a token-mint failure rolls back the new
        # user too, otherwise we'd be left with a registered account
        # that can't log in until manual cleanup.
        try:
            with transaction.atomic():
                user = SignupOperation(email=email, password=password).run()
                return _browser_auth_response(user, status_code=status.HTTP_201_CREATED)
        except EmailAlreadyExists:
            return _email_taken()


class LoginView(APIView):
    """POST /v1/auth/login, verify credentials + sign in via cookie."""

    # No authentication: this view never reads request.user, and a dead
    # session cookie must not turn a sign-in into a 401.
    authentication_classes: list = []
    permission_classes = [AccountsOffered]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        password = serializer.validated_data["password"]

        base_user = authenticate(request, username=email, password=password)
        if base_user is None or not base_user.is_active:
            return _err(
                AuthErrorCode.INVALID_CREDENTIALS,
                "The email or password is incorrect.",
                status.HTTP_401_UNAUTHORIZED,
            )
        user = cast(User, base_user)
        return _browser_auth_response(user)


class LogoutView(APIView):
    """POST /v1/auth/session/logout (and /v1/auth/logout), revoke the session's
    tokens + clear its cookies. Only the session route receives the refresh
    cookie; /v1/auth/logout serves bearer logout.

    Runs without the auth class: an expired access cookie must not stop a
    logout from revoking the refresh token behind it. A bearer logout (the
    CLI) revokes its token and is CSRF-exempt, since no browser attaches it.
    Every other logout runs the Origin check first, with or without cookies,
    so a cross-site form POST can't force-logout a signed-in user (its
    response would otherwise delete the session cookies). From an allowed
    Origin, no credential at all still clears whatever cookies are left.
    """

    authentication_classes: list = []
    permission_classes: list = []

    def post(self, request):
        django_request = request._request
        access = access_cookie(django_request)
        refresh = refresh_cookie(django_request)
        token_value = extract_request_token(django_request)
        if token_value and token_value != access:
            TokenService.Global.revoke(token_value)
        else:
            # Every non-bearer logout, cookies or not: the response deletes
            # the session cookies, and a cross-site form POST (which carries
            # no Lax cookies) must not be able to trigger that.
            enforce_cookie_origin(django_request)
            if access:
                TokenService.Global.revoke(access)
            if refresh:
                TokenService.Global.revoke_refresh(refresh)
        response = Response({"detail": "logged out"})
        delete_session_cookies(response)
        return response


class SessionRefreshView(APIView):
    """POST /v1/auth/session/refresh, the browser's rotation: the refresh cookie for a
    new pair, both cookies re-set, `{user}` back.

    Runs without the auth class, which would refuse the very request this
    exists for (an access cookie that just lapsed), so the cookie Origin check
    runs here. A dead refresh token clears both cookies (the session is over);
    a rotation already in flight answers 409 and leaves them, since the
    winning request is about to set the new pair.
    """

    authentication_classes: list = []
    permission_classes = [AccountsOffered]

    def post(self, request):
        django_request = request._request
        enforce_cookie_origin(django_request)
        presented = refresh_cookie(django_request)
        if not presented:
            return _err(AuthErrorCode.MISSING_REFRESH_TOKEN, "no refresh cookie", status.HTTP_401_UNAUTHORIZED)
        try:
            access, refresh, ttl = TokenService.Global.rotate(presented)
        except RefreshRefused as refused:
            response = _refusal(refused)
            if not isinstance(refused, RefreshInFlight):
                delete_session_cookies(response)
            return response
        return _session_response(cast(User, access.user), access.token, ttl, refresh.token)


class MeView(APIView):
    """GET /v1/auth/me, current user record. Cookie OR bearer auth."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(auth_user_wire(request.user).model_dump(mode="json"))


class TokensRefreshView(APIView):
    """POST /v1/auth/tokens/refresh, CLI bearer rotation.

    Stateless: accepts the refresh token in the body, returns a fresh
    `{access_token, refresh_token, expires_in, token_type, user}` pair.
    Rotation is `TokenService.Global.rotate`, shared with the browser:
    the old refresh token is revoked as the new pair is minted, with the
    same grace window, 409 and reuse detection.
    """

    permission_classes = [AccountsOffered]

    def post(self, request):
        serializer = RefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        refresh_token = serializer.validated_data["refresh_token"]
        try:
            access, new_refresh, ttl = TokenService.Global.rotate(refresh_token)
        except RefreshRefused as refused:
            return _refusal(refused)
        user = cast(User, access.user)
        return Response(TokenPairSerializer.build(user, access, new_refresh, ttl).data)


class TokensRevokeView(APIView):
    """POST /v1/auth/tokens/revoke, bearer "logout".

    Revokes the access token carried in the Authorization header. Doesn't
    touch cookies (callers using cookies should use /v1/auth/session/logout).
    """

    permission_classes: list = []

    def post(self, request):
        token_value = extract_request_token(request._request)
        if token_value:
            TokenService.Global.revoke(token_value)
        return Response({"detail": "revoked"})


class CliTokensView(APIView):
    """`/v1/auth/cli-tokens`, personal access tokens for the current user.

    POST mints one (returning the raw token ONCE); GET lists the active
    ones (metadata only). Both require an authenticated user; the headless
    cold-start path uses the `issue_cli_token` management command instead.

    POST additionally rejects PAT-authenticated requests: a personal
    access token can't mint other tokens, or a leaked PAT could bootstrap
    fresh credentials that outlive its own revocation (GitHub blocks
    PAT->PAT creation for the same reason).
    """

    permission_classes = [permissions.IsAuthenticated]

    def get_permissions(self):
        # Minting is a way to obtain a credential, so a hosted deployment
        # refuses it (checked first, so the refusal names the reason). Listing
        # stays open: it is how a user finds a token to revoke.
        if self.request.method == "POST":
            return [AccountsOffered(), *super().get_permissions()]
        return super().get_permissions()

    def post(self, request):
        if request_is_cli_token(request):
            return _err(
                AuthErrorCode.PAT_CANNOT_MINT,
                "personal access tokens can't mint other tokens; sign in with the browser "
                "login, or use the issue_cli_token command on the server",
                status.HTTP_403_FORBIDDEN,
            )
        serializer = CliTokenCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token, raw_token = CliTokenService.Global.mint(
            request.user,
            name=serializer.validated_data["name"],
            expires_in_days=serializer.validated_data.get("expires_in_days"),
        )
        # Serialize the model once (keeps the field list in CliTokenSerializer)
        # and tack on the one-time raw token, which the model doesn't carry.
        body = CliTokenSerializer(token).data
        body["token"] = raw_token
        return Response(body, status=status.HTTP_201_CREATED)

    def get(self, request):
        tokens = CliTokenService.Global.list_for_user(request.user)
        return Response(CliTokenSerializer(tokens, many=True).data)


class CliTokenDetailView(APIView):
    """DELETE /v1/auth/cli-tokens/{id}, revoke one of the user's tokens."""

    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, token_id: str):
        if not CliTokenService.Global.revoke(request.user, token_id):
            return _err(
                AuthErrorCode.NOT_FOUND,
                "no such token for this user",
                status.HTTP_404_NOT_FOUND,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class WhoamiView(APIView):
    """GET /v1/auth/whoami, diagnostic; see what the server sees."""

    permission_classes: list = []

    def get(self, request):
        from .constants import AUTHORIZATION_META_KEY  # local to avoid header churn

        return Response(
            {
                "cookies_seen": sorted(request._request.COOKIES.keys()),
                "has_auth_header": AUTHORIZATION_META_KEY in request._request.META,
                "user": auth_user_wire(request.user).model_dump(mode="json") if request.user is not None else None,
            }
        )
