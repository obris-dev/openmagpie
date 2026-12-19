"""How a secret reads back masked, shared by everything that holds one: a
step's config (`webhook`: its URL path/query, header values and `auth`
secret; `bower`: its webhook URL, whose path carries the token), a saved
webhook, a connection and a saved OpenBower signal. The redaction sentinel + URL masking live here so
the read path and the edit round-trip (`redacted_dump` /
`merge_preserving`) agree on one representation.
"""

from urllib.parse import urlsplit

# What a redacted secret is dumped as, and recognized by on an edit
# round-trip (the operator leaving it masked means "keep the stored one").
REDACTED = "***"
# A URL sent back masked with nothing saved behind it to restore: refused, never
# saved (and sent to) as typed.
URL_MASKED_REFUSAL = f"the URL can't be {REDACTED}: enter it"


class SecretNotKeptError(ValueError):
    """A secret sent back masked that can't be kept (nothing saved behind it,
    or the URL moved to another host), naming the config `field` it's in
    (`auth.bearer.token`, `headers.X-Team`), so a refusal lands under it."""

    def __init__(self, message: str, field: str) -> None:
        super().__init__(message)
        self.field = field


def redact_url(url: str) -> str:
    """Mask a delivery URL to `scheme://host[:port]/***`: the path/query
    (where tokens often hide) are dropped, the destination host kept so the
    redacted view stays recognizable. NEVER raises ; it's on the read path
    (GET / CLI preview), so a malformed stored URL falls back to the bare
    sentinel rather than 500ing the listing.

    `.hostname` and `.port` are read inside the try because both can raise
    on a degenerate URL (an out-of-range port). An IPv6 host is
    re-bracketed: `parts.hostname` strips the `[]`, so without this the
    rebuilt netloc would reparse to a different (or null) host."""
    try:
        parts = urlsplit(url)
        host = parts.hostname
        port = parts.port  # property; raises ValueError on out-of-range
    except ValueError:
        return REDACTED
    if not parts.scheme or not host:
        return REDACTED
    if ":" in host:  # IPv6 literal, re-add the brackets hostname stripped
        host = f"[{host}]"
    netloc = f"{host}:{port}" if port else host
    return f"{parts.scheme}://{netloc}/{REDACTED}"


def restore_masked_url(submitted: str, prior_url: str | None) -> str:
    """The URL to keep on an edit: the prior one only when the operator sent
    back precisely the masked form shown for it (`redact_url(prior)`), not
    one that merely looks masked, so a real URL ending in `/***` is kept."""
    if prior_url is not None and submitted == redact_url(prior_url):
        return prior_url
    return submitted


def looks_redacted_url(url: str) -> bool:
    """Conservative 'might this be a masked URL?' check, by shape.

    Used ONLY to REFUSE an ambiguous secret merge (a false positive there
    is a safe, recoverable refusal) ; NEVER to silently restore a prior
    secret. The restore path compares against the exact `redact_url(prior)`
    instead, so a real URL that merely ends in `/***` is kept, not swapped."""
    return url == REDACTED or url.endswith(f"/{REDACTED}")
