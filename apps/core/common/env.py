"""Tiny env-parsing helpers.

Settings boolean reads like
    AUTH_COOKIE_SECURE = os.environ.get("X", "false").lower() == "true"
are whitespace-fragile, a trailing newline or leading space from a
secrets manager flips the meaning silently. `env_bool` strips before
comparing.
"""

from __future__ import annotations

import ipaddress
import os
import re
from enum import StrEnum

from django.core.exceptions import ImproperlyConfigured


def env_bool(name: str, default: str = "false") -> bool:
    """Return True iff the env var (after strip + casefold) equals 'true'.

    Anything else (including unset -> falls back to `default`, then
    'false' / '0' / 'no' / empty) is False. Whitespace and case
    differences don't change the result.
    """
    return os.environ.get(name, default).strip().lower() == "true"


def split_csv(value: str) -> list[str]:
    """Comma-separated string -> list of stripped, non-empty items.

    The canonical parse for our comma-separated env vars: a stray space or
    trailing newline from a secrets manager shouldn't create phantom '' entries
    or leave surrounding whitespace on a value.
    """
    return [item.strip() for item in value.split(",") if item.strip()]


def env_list(name: str, default: str = "") -> list[str]:
    """Comma-separated env var -> list of stripped, non-empty items (`split_csv`
    of the value). Unset -> `default` -> []."""
    return split_csv(os.environ.get(name, default))


# A host name's label: letters, digits, `-` inside, and `_` (compose service names).
_LABEL = re.compile(r"[A-Za-z0-9_]([A-Za-z0-9_-]*[A-Za-z0-9_])?")


def env_host(name: str) -> str:
    """Env var -> a bare host: a name, an IPv4 address, or an IPv6 one in
    brackets (`[fd00::1]`); no scheme, port or path. Unset or empty -> "".
    Anything else raises ImproperlyConfigured, so a value that can't be a host
    stops boot instead of showing up later as a bad address."""
    raw = os.environ.get(name, "").strip()
    if not raw or _is_host(raw):
        return raw
    raise ImproperlyConfigured(
        f"{name}={raw!r} isn't a host name or IP. Give just the host (an IPv6 one in brackets), "
        "e.g. host.docker.internal."
    )


def _is_host(value: str) -> bool:
    if value.startswith("[") and value.endswith("]"):
        try:
            ipaddress.IPv6Address(value[1:-1])
        except ValueError:
            return False
        return True
    labels = value.split(".")
    return len(value) <= 253 and all(_LABEL.fullmatch(label) for label in labels)


def env_enum[E: StrEnum](name: str, enum: type[E], default: E) -> E:
    """Env var -> a member of `enum` (stripped, lowercased). Unset -> `default`.
    An unknown value raises ImproperlyConfigured naming the valid choices, so a
    typo stops boot instead of quietly running in a mode nobody picked."""
    raw = os.environ.get(name, default.value).strip().lower()
    try:
        return enum(raw)
    except ValueError:
        choices = ", ".join(member.value for member in enum)
        raise ImproperlyConfigured(f"{name}={raw!r} is not one of: {choices}.") from None
