"""EXCLUDED_MODELS: the package models deliberately left out of the schema,
each with a reason (re-exported by `models`, the registry)."""

# Models DELIBERATELY left out of the schema. The completeness guard fails on
# any package model that is neither emitted nor named here, so this list is the
# record of every conscious exclusion (add to it only with a reason). Names,
# not classes, so a removed model surfaces as a stale entry.
EXCLUDED_MODELS = frozenset(
    {
        # Abstract bases: never serialized on their own; their fields are
        # inlined into the concrete subclasses that ARE in the schema.
        # FeedConfig is field-less (CuratedFeedConfig is the concrete wire
        # shape), excluded for parity with WatchActionConfigBase.
        "FeedConfig",
        "WatchActionConfigBase",
        "EngineActionConfigBase",
        "OutputFieldsConfigBase",
        "DeliveryConfigBase",
        "DeliveryCadenceFields",
        "DeliveryItemFields",
        "_BowerConnectCommon",
        "ConnectionSettingsBase",
        "ConnectionSettingsInput",
        "_AuthBase",
        "WebhookTarget",
        "TargetFields",
        "SourceFields",
        "_HackerNewsSpec",
        # Kind-independent field bases for the action-node + run unions; their
        # fields inline into the per-kind members (which ARE in the contract).
        "WatchActionWireFields",
        "_BuiltinActionWire",
        "WatchActionInputFields",
        "WatchActionRunFields",
        # Outbound webhook body: what magpie POSTs to a third-party webhook.
        # It reaches the API only as WatchActionDeliveryView.request_payload, an
        # opaque dict, so it crosses the wire untyped and needs no schema def.
        "WebhookPayload",
        "WebhookItem",
        "WebhookSource",
        "WebhookWatchRef",
        "WebhookWindow",
        # Outbound OpenBower push body: reaches the API only inside
        # request_payload, like the webhook's.
        "BowerPush",
        "BowerRow",
        # What a connection's service reported, as kept on its row: never on
        # the wire, which shows it as ConnectionStatusResponse.
        "ConnectionReport",
        "LLMReport",
        "SlackReport",
    }
)
