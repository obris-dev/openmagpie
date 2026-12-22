"""Startup check: the web app's host must be able to see the session cookie.

The web app's middleware and server-side /me read the session cookie on the
app's own host, and the API sets it host-only unless AUTH_COOKIE_DOMAIN names
a parent domain. A split app/API host without one boots fine and then loops at
sign-in with no error anywhere, so it is refused at startup instead.
"""

from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

# A suggested cookie domain needs at least `name.tld`, never a bare public suffix.
_MIN_PARENT_LABELS = 2


def check_session_cookie_scope() -> None:
    """Raise ImproperlyConfigured when the API's session cookie can't reach the
    web app's host. A hosted deployment offers no sessions, so it is exempt,
    and so is a server with either URL unset (a self-hosted install): its app
    and API share one address, whatever that is."""
    if settings.OPENMAGPIE_DEPLOYMENT.is_hosted or not (settings.APP_BASE_URL and settings.BASE_URL):
        return
    api, app = _host(settings.BASE_URL), _host(settings.APP_BASE_URL)
    if api == app:  # ports don't scope cookies
        return
    domain = settings.AUTH_COOKIE_DOMAIN
    if domain and _domain_covers(domain, api) and _domain_covers(domain, app):
        return
    raise ImproperlyConfigured(_explain(api, app, domain))


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def _domain_covers(domain: str, host: str) -> bool:
    """Cookie domain-matching: `.example.com` covers example.com and any subdomain."""
    bare = domain.lstrip(".").lower()
    return host == bare or host.endswith(f".{bare}")


def _shared_parent(a: str, b: str) -> str | None:
    """The longest parent domain two hosts share, or None below `name.tld`."""
    shared: list[str] = []
    for left, right in zip(reversed(a.split(".")), reversed(b.split(".")), strict=False):
        if left != right:
            break
        shared.insert(0, left)
    return ".".join(shared) if len(shared) >= _MIN_PARENT_LABELS else None


def _explain(api: str, app: str, domain: str | None) -> str:
    parent = _shared_parent(api, app)
    if parent is None:
        fix = "Serve the web app and API from one host, or from subdomains of one domain."
    else:
        fix = f"Set AUTH_COOKIE_DOMAIN=.{parent} in the core environment and recreate core."
    current = f" (AUTH_COOKIE_DOMAIN={domain!r} does not cover both)" if domain else ""
    return (
        f"The web app ({app}) and API ({api}) are on different hosts, so the app "
        f"can't see the session cookie and sign-in would loop{current}. {fix}"
    )
