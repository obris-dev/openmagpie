"""Where an outbound call may go, shared by every kind of address the app
calls (a webhook, an OpenBower signal, a connection's service): the
structural check (`check_delivery_url`) and where a URL sends
(`url_origin`), which decides whether a saved secret may follow it."""

from urllib.parse import urlsplit


def check_delivery_url(url: str, *, what: str = "url") -> str:
    """Structural check: an http(s) URL with a host AND an in-range port.
    The SSRF gate (private-IP / require-https) is settings-coupled, so it
    lives in `watches.policy` (write) + the impl (send), not here. A
    redacted `scheme://host/***` still passes (host + scheme present), so
    an edit that leaves the URL masked validates and `merge_preserving`
    restores the real one.

    The port is validated HERE so a bad one can never persist: `.port` is
    a lazy property that raises only on access, so a URL like
    `https://h:99999/p` would otherwise pass and then crash every read
    (redacted_dump) and the send-time resolve.

    A space or a backslash anywhere is refused: urlsplit takes them into the
    host (`https://h.example.com\\in` has host `h.example.com\\in`), so the URL
    would save and then fail on every send, where a browser reads `\\` as
    `/` and the app's form would have let it through. So is a control
    character (NUL, DEL, the rest below space): the HTTP client refuses one
    outright, so it would save and then fail every call. `what` is how a
    refusal names it (`url`, or a connection's "the address")."""
    if "\\" in url or any(char.isspace() for char in url):
        raise ValueError(f"{what} can't hold a space or a backslash")
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in url):
        raise ValueError(f"{what} can't hold a control character")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(f"{what} must be an http(s) URL with a host")
    try:
        parts.port  # noqa: B018 - property access validates the port range
    except ValueError:
        raise ValueError(f"{what} has an out-of-range port") from None
    return url


_DEFAULT_PORTS = {"http": 80, "https": 443}


def url_origin(url: str) -> tuple[str, str | None, int | None]:
    """Where `url` sends: its scheme, host and port (a default port as its
    number, so `https://h` and `https://h:443` are the same place; the host
    lowercased, as urlsplit gives it)."""
    try:
        parts = urlsplit(url)
        scheme = parts.scheme.lower()
        port = parts.port
        return scheme, parts.hostname, port if port is not None else _DEFAULT_PORTS.get(scheme)
    except ValueError:
        return "", None, None
