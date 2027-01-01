"""Which outbound rules a kind's address follows (`common.outbound_policy`),
as its `CONNECTION_KINDS` entry names them (`outbound`): OpenBower and Slack
the webhook rules, an LLM its own (`LLM_BLOCK_PRIVATE_IPS`), so a self-hosted
server's local LLM isn't refused by the rules that keep webhooks off its
network."""

from common.outbound_policy import LLM_POLICY, WEBHOOK_POLICY, OutboundPolicy
from openmagpie_schema.connection_kinds import CONNECTION_KINDS, ConnectionOutbound
from openmagpie_schema.connections import ConnectionKind

# Each set of rules an entry can name (held to `ConnectionOutbound` by a test).
OUTBOUND_POLICIES: dict[ConnectionOutbound, OutboundPolicy] = {
    ConnectionOutbound.WEBHOOK: WEBHOOK_POLICY,
    ConnectionOutbound.LLM: LLM_POLICY,
}


def policy_of(kind: ConnectionKind) -> OutboundPolicy:
    """The outbound rules a connection of `kind` follows."""
    return OUTBOUND_POLICIES[CONNECTION_KINDS[kind].outbound]
