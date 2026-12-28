"""Which rules a call to a user's address follows (`OutboundPolicy`): https
required, private addresses blocked, each read from its own setting when
asked. Webhooks, OpenBower and the like follow `WEBHOOK_POLICY`
(`WEBHOOK_REQUIRE_HTTPS`, `WEBHOOK_BLOCK_PRIVATE_IPS`); an LLM connection
follows `LLM_POLICY` (`LLM_BLOCK_PRIVATE_IPS`, never https required), so a
self-hosted server's local LLM keeps working when webhooks are kept off its
network. The checks themselves are `common.ssrf.destination_block_reason`."""

from dataclasses import dataclass

from django.conf import settings


@dataclass(frozen=True)
class OutboundPolicy:
    """The settings an address's rules are read from; `require_https_setting`
    None means https is never required."""

    require_https_setting: str | None
    block_private_setting: str

    @property
    def require_https(self) -> bool:
        return bool(self.require_https_setting and getattr(settings, self.require_https_setting))

    @property
    def block_private_ips(self) -> bool:
        return bool(getattr(settings, self.block_private_setting))


WEBHOOK_POLICY = OutboundPolicy("WEBHOOK_REQUIRE_HTTPS", "WEBHOOK_BLOCK_PRIVATE_IPS")
LLM_POLICY = OutboundPolicy(None, "LLM_BLOCK_PRIVATE_IPS")
