"""Checks of a connection's settings shared across kinds: an address
(`check_service_address`) and a secret (`check_key_text`) as they're typed."""

from __future__ import annotations

from urllib.parse import urlsplit

from .urls import check_delivery_url


def check_service_address(v: str, *, what: str, sign_in: str, extras: str) -> str:
    """A service's address as it's typed (`what` it's called): a URL with no
    sign-in in it (`sign_in`: the secret is the credential, and the address
    is shown in the clear) and nothing after `#` or `?` (`extras`: a path is
    added to the end), without a trailing `/`."""
    url = check_delivery_url(v.strip(), what=what)
    parts = urlsplit(url)
    if parts.username is not None or parts.password is not None:
        raise ValueError(sign_in)
    if "#" in url or "?" in url:
        raise ValueError(extras)
    return url.rstrip("/")


def check_key_text(v: str, *, words: str = "API key") -> str:
    """A secret as it's pasted (`words`: what it's called): no space inside, nothing but printable
    ASCII (it's sent in a header, and an invisible character from copying,
    a zero-width space, would fail every call)."""
    if any(char.isspace() for char in v):
        raise ValueError(f"the {words} can't hold a space; check it was copied whole")
    if not (v.isascii() and v.isprintable()):
        raise ValueError(f"the {words} has a character it can't (often an invisible one from copying); copy it again")
    return v
