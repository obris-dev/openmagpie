"""Cookie-based auth.

A browser session is two HttpOnly credential cookies plus a hint:

- `auth_token`, the access token, path `/`, read back by
  `auth_backends.resolve_request_user` on every request.
- `auth_refresh`, the refresh token, scoped to the session routes
  (`/<version>/auth/session`) so it travels only to refresh and logout.
- `auth_session`, a non-secret `1` on path `/` that lives as long as the
  refresh cookie. The web app's middleware checks it to know a session can be
  resumed once the access cookie lapses, since it can't see `auth_refresh`.

All are set on signup / login / refresh responses and cleared together.

We use the OAuth Toolkit access token as the cookie body so:
  - Browser sessions and CLI Bearer tokens share the same revocation model.
  - Refresh / expiry semantics are identical across surfaces.
"""

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from rest_framework.request import Request

from .services.tokens import refresh_ttl_seconds

AUTH_COOKIE_NAME = "auth_token"
REFRESH_COOKIE_NAME = "auth_refresh"
SESSION_HINT_COOKIE_NAME = "auth_session"
SESSION_HINT_VALUE = "1"
# The refresh cookie's name when it lived on path `/`. A browser still holding
# one is read as a fallback and has it cleared the next time the session's
# cookies are set or removed. A new name (not just a new path) keeps the two
# from ever arriving together, where the stale rotated-away one could win and
# read as a replay.
LEGACY_REFRESH_COOKIE_NAME = "refresh_token"
AUTH_COOKIE_PATH = "/"
AUTH_COOKIE_SAMESITE = "Lax"


def refresh_cookie_path() -> str:
    """The refresh cookie's path: the cookie session's routes only (refresh and
    logout), so the refresh token travels nowhere else."""
    return f"/{settings.API_VERSION_PREFIX}/auth/session"


def access_cookie(request: HttpRequest | Request) -> str | None:
    """The browser's access token from `auth_token`, or None when absent or empty."""
    return request.COOKIES.get(AUTH_COOKIE_NAME) or None


def refresh_cookie(request: HttpRequest | Request) -> str | None:
    """The browser's refresh token, or None when absent or empty: `auth_refresh`,
    else the legacy `refresh_token` from before the cookie was path-scoped."""
    return request.COOKIES.get(REFRESH_COOKIE_NAME) or request.COOKIES.get(LEGACY_REFRESH_COOKIE_NAME) or None


def _cookie_domain() -> str | None:
    return getattr(settings, "AUTH_COOKIE_DOMAIN", None) or None


def _set(response: HttpResponse, name: str, value: str, max_age: int, path: str = AUTH_COOKIE_PATH) -> None:
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        httponly=True,
        samesite=AUTH_COOKIE_SAMESITE,
        secure=getattr(settings, "AUTH_COOKIE_SECURE", True),
        path=path,
        domain=_cookie_domain(),
    )


def _delete(response: HttpResponse, name: str, path: str = AUTH_COOKIE_PATH) -> None:
    # Path and domain must match _set or the browser keeps the old cookie:
    # a delete only takes effect when (name, path, domain) all match.
    response.delete_cookie(name, path=path, domain=_cookie_domain(), samesite=AUTH_COOKIE_SAMESITE)


def set_auth_cookie(response: HttpResponse, token_value: str, max_age: int) -> HttpResponse:
    """Attach `auth_token=<token>` to the response with the configured TTL."""
    _set(response, AUTH_COOKIE_NAME, token_value, max_age)
    return response


def delete_auth_cookie(response: HttpResponse) -> HttpResponse:
    _delete(response, AUTH_COOKIE_NAME)
    return response


def set_refresh_cookie(response: HttpResponse, token_value: str) -> HttpResponse:
    """Attach `auth_refresh=<token>` on the session routes and the `auth_session`
    hint on `/`, both kept for the refresh token's lifetime; clear any legacy
    `refresh_token`."""
    ttl = refresh_ttl_seconds()
    _set(response, REFRESH_COOKIE_NAME, token_value, ttl, path=refresh_cookie_path())
    _set(response, SESSION_HINT_COOKIE_NAME, SESSION_HINT_VALUE, ttl)
    _delete(response, LEGACY_REFRESH_COOKIE_NAME)
    return response


def delete_refresh_cookie(response: HttpResponse) -> HttpResponse:
    _delete(response, REFRESH_COOKIE_NAME, path=refresh_cookie_path())
    _delete(response, SESSION_HINT_COOKIE_NAME)
    _delete(response, LEGACY_REFRESH_COOKIE_NAME)
    return response


def set_session_cookies(response: HttpResponse, access_token: str, access_ttl: int, refresh_token: str) -> HttpResponse:
    """Both browser session cookies: the access token for requests, the refresh
    token for resuming once it lapses."""
    set_auth_cookie(response, access_token, access_ttl)
    set_refresh_cookie(response, refresh_token)
    return response


def delete_session_cookies(response: HttpResponse) -> HttpResponse:
    delete_auth_cookie(response)
    delete_refresh_cookie(response)
    return response
