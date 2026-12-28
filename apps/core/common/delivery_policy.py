"""The write-time check on a delivery URL (a webhook step's, an OpenBower
step's, a saved webhook's), in one place so each write applies the same
rule: https when required, and no IP-literal host in a blocked range. DNS is
checked again at send time (`destination_block_reason(resolve_dns=True)`),
since a hostname's address can change between save and send."""

from common.outbound_policy import OutboundPolicy
from common.ssrf import destination_block_reason


def delivery_url_block_reason(url: str, *, policy: OutboundPolicy) -> str | None:
    """Why `url` can't be a delivery destination under `policy`, in a few
    words ("a private address"), or None; a caller words its own refusal
    around it."""
    return destination_block_reason(
        url,
        require_https=policy.require_https,
        block_private_ips=policy.block_private_ips,
        resolve_dns=False,
    )


def delivery_url_refusal(url: str, *, policy: OutboundPolicy) -> str | None:
    """Why `url` can't be saved as a delivery destination under `policy`, or None."""
    reason = delivery_url_block_reason(url, policy=policy)
    return f"url rejected: {reason}" if reason else None
