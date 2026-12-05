"""Who is calling: the CLI's identity on the wire (device-flow client info,
User-Agent) and the TLS-verification switch its HTTP clients share."""

from __future__ import annotations

import os
import platform
import socket

from .. import __version__

# Explicit verify on the httpx.Client. httpx defaults to True; we name
# it in code so it's never silently downgraded by a future library
# default change. Set MAGPIE_INSECURE_SKIP_TLS_VERIFY=1 to opt out
# (corporate-MITM proxy scenarios only).
_VERIFY_TLS = os.environ.get("MAGPIE_INSECURE_SKIP_TLS_VERIFY") != "1"


def _hostname() -> str:
    """Best-effort hostname; falls back to 'unknown' rather than raising.

    `socket.gethostname()` raises `OSError` (gaierror is a subclass) on
    DNS / name-resolution failure ; nothing else is a normal outcome."""
    try:
        return socket.gethostname() or "unknown"
    except OSError:
        return "unknown"


def client_info() -> dict[str, str]:
    """Structured identity payload sent to the device-flow authorize
    endpoint. Just enough for a human to answer "is this my CLI on my
    machine?":

      - `name` + `version`: which product is asking
      - `hostname`: which machine it's running on

    OS / Python runtime details are intentionally left out, they're
    debug noise on a security UI, and we don't audit them anyway.
    """
    return {
        "name": "magpie-cli",
        "version": __version__,
        "hostname": _hostname(),
    }


def _user_agent() -> str:
    """HTTP User-Agent for log / debugging visibility only.

    NOT the source of truth for the authorize page, that uses the
    structured `client_info` in the request body. The UA exists so
    server logs say something more useful than `python-httpx/0.28.x`.
    """
    return f"magpie-cli/{__version__} ({platform.system()}; Python/{platform.python_version()})"
