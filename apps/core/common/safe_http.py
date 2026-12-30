"""SSRF-safe HTTP client with pinned-IP DNS resolution.

Closes the DNS-rebinding TOCTOU in the plain block-then-fetch pattern (resolve +
check, then httpx independently re-resolves and connects): here a hostname is
resolved ONCE, the resolved IP is validated against `common.ssrf.ip_is_blocked`,
and the connection is made to THAT IP, so httpx never re-resolves the name. TLS
SNI + certificate verification still use the original hostname (httpcore drives
`start_tls` with it), so HTTPS verification is unchanged. Re-pins on every
redirect hop (each hop is a fresh connection through the backend).

Used for fetches of UNTRUSTED URLs (the relevance engine's lazy external-link
article fetch). The block here is unconditional (a submitter's link is never
trusted), unlike the operator-gated `validate_request_url` used for RSS feeds.

`outbound_block_reason` is the policy check (`common.outbound_policy`, the
WEBHOOK_* one unless a caller names another) every call to a user's address
asks first: deliveries (`watches.actions._http_delivery`), every call to
OpenBower's API (`integrations.openbower.services.client`) and to Slack's
(`integrations.slack.services.client`). `guarded_request` is how those
clients then call: the pinned transport when private
addresses are blocked, never following a redirect. (Deliveries call through
their own sender, re-checking the policy but not pinning.)

Wiring note: httpx.HTTPTransport exposes no `network_backend`, so we subclass
httpcore's SyncBackend and swap it onto the transport's connection pool. Both
touch httpcore internals, so apps/core bounds httpcore to 1.x (a 2.x can't be
resolved and silently break pinning); the TLS-against-hostname behavior was
verified against a real HTTPS host.
"""

import ipaddress
import socket
import time
from typing import Any

import httpx
from httpcore import ConnectError, ConnectionPool, NetworkStream
from httpcore._backends.sync import SyncBackend

from common.outbound_policy import OutboundPolicy
from common.ssrf import destination_block_reason, ip_is_blocked

# The 4xx statuses that say the other end can't answer now (request timeout,
# too many requests), so trying again later may work: a delivery retries
# them, an OpenBower API call reads them as unreachable. Every other 4xx is
# a refusal the same request will get again.
RETRY_LATER_4XX = frozenset({httpx.codes.REQUEST_TIMEOUT, httpx.codes.TOO_MANY_REQUESTS})


class SsrfBlocked(Exception):
    """The pinned-IP guard refused to connect to a blocked address."""


# An answer `guarded_request` reads: a service's small JSON (a key check, a
# created signal, a signal's columns), never more.
GUARDED_MAX_BYTES = 1 << 20
# Headers that describe the body as sent, dropped once it's read (decoded).
_AS_SENT = frozenset({"content-encoding", "content-length", "transfer-encoding"})


class ResponseOutOfBounds(httpx.TransportError):
    """An answer over `GUARDED_MAX_BYTES`, or still arriving past the call's
    time budget (an `httpx.HTTPError`, as an unreachable service is)."""


class _PinnedBackend(SyncBackend):
    """SyncBackend that resolves the host once, validates the IP, and connects to
    that pinned IP (so httpx can't re-resolve). TLS is left to httpcore, which
    uses the original hostname for SNI + cert verification."""

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Any = None,
    ) -> NetworkStream:
        try:
            ipaddress.ip_address(host)
            target = host  # already an IP literal: no DNS lookup
        except ValueError:
            try:
                infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
            except OSError as exc:
                # Resolution failure -> an httpcore transport error (httpx maps it to
                # httpx.ConnectError), so fetch_url_safely's documented "httpx.* on
                # transport errors" contract holds instead of leaking a raw OSError.
                # OSError (not just gaierror): getaddrinfo can raise other OSError
                # subclasses (e.g. EAI_SYSTEM), and gaierror is itself an OSError.
                raise ConnectError(str(exc)) from exc
            target = str(infos[0][4][0])  # sockaddr[0] is the address string
        # INVARIANT: validate and connect to EXACTLY `target` (one resolved IP).
        # Do NOT add a happy-eyeballs / multi-address fallback that tries
        # infos[1..] without re-running ip_is_blocked per candidate -- that would
        # connect to an unvalidated address and reopen the SSRF hole.
        if ip_is_blocked(ipaddress.ip_address(target)):
            raise SsrfBlocked(f"blocked connection target {target} (host {host!r})")
        return super().connect_tcp(
            target, port, timeout=timeout, local_address=local_address, socket_options=socket_options
        )


def pinned_transport(**kwargs: Any) -> httpx.HTTPTransport:
    """An httpx transport whose connections resolve-once + validate + pin the IP
    (and re-pin per redirect hop). `kwargs` pass through to HTTPTransport (e.g.
    `verify`)."""
    transport = httpx.HTTPTransport(**kwargs)
    # httpx.HTTPTransport exposes no `network_backend`, so swap it on the pool
    # directly (httpcore internals; apps/core bounds httpcore to 1.x). `_pool` is typed as a
    # union (ConnectionPool | SOCKSProxy); a plain (proxy-less) transport always
    # uses ConnectionPool -- narrow to it so the assignment is typed AND that
    # invariant is enforced at runtime.
    pool = transport._pool
    if not isinstance(pool, ConnectionPool):  # pragma: no cover - proxy-less transport always uses ConnectionPool
        raise RuntimeError(f"cannot pin IP: expected ConnectionPool, got {type(pool).__name__}")
    pool._network_backend = _PinnedBackend()
    return transport


def outbound_block_reason(url: str, *, policy: OutboundPolicy, resolve_dns: bool = True) -> str | None:
    """Why `policy` (the WEBHOOK_* one unless said) refuses a call to `url`,
    or None when it may go: its host resolved (`resolve_dns`), or only its
    scheme and an IP literal (no lookup, so a resolver's hiccup isn't read as
    a refusal)."""
    return destination_block_reason(
        url,
        require_https=policy.require_https,
        block_private_ips=policy.block_private_ips,
        resolve_dns=resolve_dns,
    )


def guarded_request(method: str, url: str, *, timeout: float, policy: OutboundPolicy, **kwargs: Any) -> httpx.Response:
    """One call to an address `outbound_block_reason` let through: pinned to
    the address checked when private addresses are blocked (nothing to pin
    when they're allowed, a local service), redirects never followed, and
    bounded: `timeout` for each step, twice it for the whole call, and the
    answer read up to `GUARDED_MAX_BYTES` (the address is a user's, so a
    service that drips or floods can't hold a worker). Raises `SsrfBlocked`
    when the host resolves to a blocked address at connect time,
    `ResponseOutOfBounds` past a bound, and httpx's errors as they come."""
    transport = pinned_transport() if policy.block_private_ips else None
    deadline = time.monotonic() + 2 * timeout
    with (
        httpx.Client(transport=transport, timeout=timeout, follow_redirects=False) as client,
        client.stream(method, url, **kwargs) as response,
    ):
        body = bytearray()
        for chunk in response.iter_bytes():
            body.extend(chunk)
            if len(body) > GUARDED_MAX_BYTES:
                raise ResponseOutOfBounds(f"{url}: answer over {GUARDED_MAX_BYTES} bytes", request=response.request)
            if time.monotonic() > deadline:
                raise ResponseOutOfBounds(
                    f"{url}: answer still arriving after {2 * timeout:g}s", request=response.request
                )
        headers = [(name, value) for name, value in response.headers.multi_items() if name.lower() not in _AS_SENT]
        return httpx.Response(response.status_code, headers=headers, content=bytes(body), request=response.request)
