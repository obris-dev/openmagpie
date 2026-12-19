"""The write-time check on a delivery URL (a webhook step's, an OpenBower
step's, a saved webhook's), in one place so each write applies the same
rule: https when required, and no IP-literal host in a blocked range. DNS is
checked again at send time (`destination_block_reason(resolve_dns=True)`),
since a hostname's address can change between save and send."""

from django.conf import settings

from common.ssrf import destination_block_reason


def delivery_url_block_reason(url: str) -> str | None:
    """Why `url` can't be a delivery destination, in a few words ("a private
    address"), or None; a caller words its own refusal around it."""
    return destination_block_reason(
        url,
        require_https=settings.WEBHOOK_REQUIRE_HTTPS,
        block_private_ips=settings.WEBHOOK_BLOCK_PRIVATE_IPS,
        resolve_dns=False,
    )


def delivery_url_refusal(url: str) -> str | None:
    """Why `url` can't be saved as a delivery destination, or None."""
    reason = delivery_url_block_reason(url)
    return f"url rejected: {reason}" if reason else None
