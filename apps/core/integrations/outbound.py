"""Which outbound rules each kind's address follows (`common.outbound_policy`):
OpenBower and Slack the webhook rules, an LLM its own (`LLM_BLOCK_PRIVATE_IPS`),
so a self-hosted server's local LLM isn't refused by the rules that keep
webhooks off its network."""

from common.outbound_policy import LLM_POLICY, WEBHOOK_POLICY, OutboundPolicy
from openmagpie_schema.connections import ConnectionKind

OUTBOUND_POLICIES: dict[ConnectionKind, OutboundPolicy] = {
    ConnectionKind.OPENBOWER: WEBHOOK_POLICY,
    ConnectionKind.LLM: LLM_POLICY,
    ConnectionKind.SLACK: WEBHOOK_POLICY,
}


def policy_of(kind: ConnectionKind) -> OutboundPolicy:
    """The outbound rules a connection of `kind` follows."""
    return OUTBOUND_POLICIES[kind]
