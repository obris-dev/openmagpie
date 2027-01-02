"""An RSS item's id: its feed's key, then the entry's guid.

A guid is the publisher's own (`<guid>` / Atom `<id>`), unique only within
one blog, so two blogs' entries can share one. The feed's key (a hash of
its normalized URL) keeps them apart, and keeps one blog read by two feeds
the same post. The hash also keeps a private feed's token out of the id a
receiver sees.
"""

import hashlib
from urllib.parse import urlsplit

# `FeedItem.external_id`'s column width.
EXTERNAL_ID_MAX = 255
# How many hex characters of the URL's sha256 a feed's key keeps.
FEED_KEY_LENGTH = 12
_DEFAULT_PORTS = {80, 443}


def normalized_feed_url(feed_url: str) -> str:
    """The feed URL as its key reads it: host lowercased without `www.`, no
    scheme, default port, trailing `/` or fragment. The query is kept: it can
    name another feed."""
    parts = urlsplit(feed_url.strip())
    host = (parts.hostname or "").lower().removeprefix("www.")
    port = f":{parts.port}" if parts.port and parts.port not in _DEFAULT_PORTS else ""
    path = parts.path.rstrip("/")
    query = f"?{parts.query}" if parts.query else ""
    return f"{host}{port}{path}{query}"


def feed_key(feed_url: str) -> str:
    """A feed's key: the first hex of its normalized URL's sha256."""
    return hashlib.sha256(normalized_feed_url(feed_url).encode()).hexdigest()[:FEED_KEY_LENGTH]


def rss_external_id(feed_url: str, guid: str) -> str:
    """An entry's id: `<feed key>:<guid>`, or `<feed key>:sha256:<guid's
    sha256>` for a guid too long for the column."""
    key = feed_key(feed_url)
    whole = f"{key}:{guid}"
    if len(whole) <= EXTERNAL_ID_MAX:
        return whole
    return f"{key}:sha256:{hashlib.sha256(guid.encode()).hexdigest()}"
