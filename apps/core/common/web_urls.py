"""Web route templates the server builds absolute URLs to: the product app
(APP_BASE_URL, or the request's own origin when it's unset) and the marketing
site (MARKETING_BASE_URL).

App paths mirror `web/packages/api-utils/src/routes.ts:webRoutes`, same wire
contract, two sides. Django can't reverse() these (the pages are Next.js, not in
Django's URLconf), so we keep one named constant per path and centralize URL
assembly in `app_url(...)` / `marketing_url(...)`.

When a page path changes, update both the TypeScript registry and this file.
"""

from __future__ import annotations

from typing import Final

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.http import HttpRequest
from rest_framework.request import Request

# App path templates. `{session_id}` style placeholders are filled by
# `app_url`'s str.format kwargs.
AUTH_DEVICE: Final[str] = "/auth/device/{session_id}"


def app_base(request: HttpRequest | Request | None) -> str:
    """The product app's origin, no trailing slash: APP_BASE_URL, or, when it's
    unset (a self-hosted install, where the app and API share one address and
    the install is reached at whatever IP or name its owner uses), the origin
    `request` came to (behind the install's proxy, its X-Forwarded-Host and
    -Proto)."""
    if settings.APP_BASE_URL:
        return settings.APP_BASE_URL.rstrip("/")
    if request is None:
        raise ImproperlyConfigured("APP_BASE_URL is unset, so a link into the app needs the request it answers.")
    return request.build_absolute_uri("/").rstrip("/")


def app_url(path: str, /, request: HttpRequest | Request | None = None, **params: object) -> str:
    """Build an absolute URL into the product app (`app_base`), for the request
    it answers.

        >>> app_url(AUTH_DEVICE, request, session_id="abc123")
        "http://localhost:3001/auth/device/abc123"
    """
    return f"{app_base(request)}{path.format(**params)}"


def marketing_url(path: str = "", /, **params: object) -> str:
    """Build an absolute URL into the marketing site (joins
    `settings.MARKETING_BASE_URL`). `path` defaults to the site root.

        >>> marketing_url()
        "https://openmagpie.ai"
    """
    base = settings.MARKETING_BASE_URL.rstrip("/")
    return f"{base}{path.format(**params)}"
