"""Where an LLM connection's address is reached: as typed, unless this server
runs in a container that reaches its own machine by another name
(`settings.LLM_LOCALHOST_ALIAS`), when an address on localhost is reached
there. The connection keeps, and every message names, the address as typed.
No Django: the install's probe (`engine.scripts.probe`) uses it too."""

from urllib.parse import urlsplit, urlunsplit

# How an address on this machine is written (0.0.0.0 as a destination is this
# machine too). Only these: another 127/8 address or `localhost.` is reached
# as typed.
LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "0.0.0.0"})


def is_loopback(base_url: str) -> bool:
    """Whether `base_url` is on this machine as typed (`LOOPBACK_HOSTS`)."""
    return urlsplit(base_url).hostname in LOOPBACK_HOSTS


def reached_url(base_url: str, alias: str) -> str:
    """The address `base_url` is called at: its host swapped for `alias` when
    it's on localhost and there is one (scheme, port and path kept), else
    `base_url` itself. An https one is then verified against the alias's
    name, not localhost's. `base_url` is a validated LLM address (no user
    or password in it)."""
    if not alias or not is_loopback(base_url):
        return base_url
    parts = urlsplit(base_url)
    netloc = alias if parts.port is None else f"{alias}:{parts.port}"
    return urlunsplit(parts._replace(netloc=netloc))
