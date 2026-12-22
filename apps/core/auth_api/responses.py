"""What the auth endpoints answer: the coded refusals (an email in use, a
closed sign-up, a refused rotation) and a signed-in response, whose tokens
ride HttpOnly cookies set for the request that earned them."""

from __future__ import annotations

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from accounts.models.user import User

from .constants import AuthErrorCode, error_body
from .cookies import set_session_cookies
from .serializers import auth_user_wire
from .services.tokens import RefreshInFlight, RefreshRefused, TokenService


def err(code: AuthErrorCode, detail: str, status_code: int) -> Response:
    return Response(error_body(code, detail), status=status_code)


EMAIL_TAKEN_WORDS = "An account with this email already exists. Sign in instead."
SIGNUP_CLOSED_WORDS = "Sign-up is closed on this server. Ask whoever runs it for an account."


def email_taken() -> Response:
    """Sign-up's 409 for an email already in use: the code and words every
    client reads, and the same words under `email`, the field it's about
    (the sign-up form shows them there)."""
    body = {**error_body(AuthErrorCode.EMAIL_TAKEN, EMAIL_TAKEN_WORDS), "email": [EMAIL_TAKEN_WORDS]}
    return Response(body, status=status.HTTP_409_CONFLICT)


def refusal(refused: RefreshRefused) -> Response:
    """A refused rotation on the wire: 409 when it is retryable (the session is
    intact), 401 when the token is dead."""
    status_code = status.HTTP_409_CONFLICT if isinstance(refused, RefreshInFlight) else status.HTTP_401_UNAUTHORIZED
    return err(refused.code, refused.detail, status_code)


def browser_auth_response(request: Request, user: User, *, status_code: int = status.HTTP_200_OK) -> Response:
    """Mint a fresh token pair, return `{user}` + both session cookies.

    Neither token is in the body: both ride HttpOnly cookies, so page script
    never holds rotation material.
    """
    access, refresh, ttl = TokenService.Global.mint_pair(user)
    return session_response(request, user, access.token, ttl, refresh.token, status_code=status_code)


def session_response(
    request: Request,
    user: User,
    access_token: str,
    ttl: int,
    refresh_token: str,
    *,
    status_code: int = status.HTTP_200_OK,
) -> Response:
    response = Response({"user": auth_user_wire(user).model_dump(mode="json")}, status=status_code)
    set_session_cookies(request, response, access_token, ttl, refresh_token)
    return response
