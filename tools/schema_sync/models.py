"""The registry: WHICH models the cross-boundary schema covers.

Three lists, kept separate from the build/guard logic in generate.py so the
"what" stays a flat, reviewable declaration:

- CONTRACT_MODELS: the roots emitted into the schema (nested models, the
  source-spec union, and enums come along by ref).
- EXCLUDED_MODELS: package models deliberately left out, each with a reason;
  the completeness guard fails on anything neither emitted nor listed here.
- INPUT_MODELS: the client-authored request roots; the mode-parity guard walks
  their $ref closure to verify the serialization-mode schema is also what the
  server validates.
"""

from openmagpie_schema.auth import AuthUser
from openmagpie_schema.backfill import BackfillJob, BackfillListResponse, BackfillPreview
from openmagpie_schema.configs import (
    HackerNewsCommentSourceSpec,
    HackerNewsFeedSourceSpec,
    RedditSubredditSourceSpec,
    RssSourceSpec,
    TwitterSearchSourceSpec,
)
from openmagpie_schema.connection_refusals import ConnectionDefaultDeleteRefusedResponse, ConnectionNeededResponse
from openmagpie_schema.connection_status import ConnectionStatusResponse
from openmagpie_schema.connections import (
    ConnectionCheckInput,
    ConnectionCheckResponse,
    ConnectionInput,
    ConnectionListResponse,
    ConnectionMutationResponse,
    ConnectionWire,
    OpenAICompatSettings,
    OpenBowerSettings,
)
from openmagpie_schema.engine import EngineListResponse, EngineStatus
from openmagpie_schema.feed import (
    CuratedFeedConfig,
    FeedInput,
    FeedItemListResponse,
    FeedItemWire,
    FeedListResponse,
    FeedMutationResponse,
    FeedView,
    FeedWire,
    SourceInput,
    SourceListResponse,
    SourceSeekResult,
    SourceSetPayload,
    SourceSetResult,
    SourceWire,
)
from openmagpie_schema.feed_change import FeedChangeInput, FeedChangeResponse
from openmagpie_schema.feed_sources import (
    FeedInUseResponse,
    SourceBatchInput,
    SourceCheckResponse,
    SourceRemoveInput,
    SourceRemoveResult,
)
from openmagpie_schema.instance import InstanceInfo
from openmagpie_schema.openbower import (
    OpenBowerSignalCreate,
    OpenBowerSignalEdit,
    OpenBowerSignalImport,
    OpenBowerSignalInUseResponse,
    OpenBowerSignalListResponse,
    OpenBowerSignalMutationResponse,
    OpenBowerSignalWire,
)
from openmagpie_schema.resources import ResourceUsedByResponse
from openmagpie_schema.send_test import TestSendResponse
from openmagpie_schema.source_kinds import SourceKindListResponse
from openmagpie_schema.telemetry import TelemetryState
from openmagpie_schema.watch import (
    ActivityListResponse,
    ActivitySeries,
    ActivitySummary,
    BowerActionInput,
    BowerConnectExisting,
    BowerConnectNew,
    BowerConnectResponse,
    BowerConnectStepNotSavedResponse,
    ExtractActionInput,
    LogActionInput,
    PluginActionInput,
    SemanticFilterActionInput,
    StepInputsResponse,
    StepInUseResponse,
    StepMoveInput,
    StepOutOfOrderResponse,
    StepTestInput,
    StepTestResponse,
    WatchActionDeliveryListResponse,
    WatchActionDeliveryView,
    WatchActionMutationResponse,
    WatchActionRunListResponse,
    WatchActionRunView,
    WatchChangeInput,
    WatchChangeResponse,
    WatchInput,
    WatchListResponse,
    WatchMutationResponse,
    WatchRunSummary,
    WatchView,
    WebhookActionInput,
)
from openmagpie_schema.watch_actions import (
    BowerConfig,
    BowerResult,
    ExtractConfig,
    ExtractResult,
    LogConfig,
    LogResult,
    SemanticFilterConfig,
    SemanticFilterResult,
    WebhookConfig,
    WebhookResult,
)
from openmagpie_schema.webhooks import (
    WebhookInput,
    WebhookInUseResponse,
    WebhookListResponse,
    WebhookMutationResponse,
    WebhookTestInput,
    WebhookTestResponse,
    WebhookWire,
)

# Root models whose schemas (and everything they reference, pulled in as
# `$defs`) make up the schema. Grouped by domain; nested models, the source
# spec discriminated union, and the enums come along automatically by ref.
CONTRACT_MODELS = [
    # Feed read + write
    FeedView,
    FeedChangeInput,
    FeedChangeResponse,
    FeedMutationResponse,
    FeedListResponse,
    FeedWire,
    FeedItemWire,
    FeedItemListResponse,
    FeedInput,
    CuratedFeedConfig,
    SourceInput,
    SourceWire,
    SourceListResponse,
    SourceSetPayload,
    SourceSetResult,
    SourceSeekResult,
    # Changing a feed's sources a batch at a time, and the in-use delete refusal
    SourceBatchInput,
    SourceCheckResponse,
    SourceRemoveInput,
    SourceRemoveResult,
    FeedInUseResponse,
    # Saved webhooks (Settings | Webhooks): read, write, and a test send
    WebhookWire,
    WebhookListResponse,
    WebhookMutationResponse,
    WebhookInput,
    WebhookTestInput,
    WebhookTestResponse,
    # What any Send a test got back (the base of Settings' and a step's answer)
    TestSendResponse,
    WebhookInUseResponse,
    # What uses a saved webhook or signal (its Used by; each in-use refusal extends it)
    ResourceUsedByResponse,
    # Connections (`/v1/connections`): read, write, a check, a request refused for
    # want of one, a refused delete; each kind's settings (secrets masked on read)
    ConnectionWire,
    ConnectionListResponse,
    ConnectionMutationResponse,
    ConnectionInput,
    ConnectionCheckInput,
    ConnectionCheckResponse,
    ConnectionStatusResponse,
    ConnectionNeededResponse,
    ConnectionDefaultDeleteRefusedResponse,
    OpenBowerSettings,
    OpenAICompatSettings,
    # Saved OpenBower signals (Settings | OpenBower, `magpie openbower
    # signal`): read, create, import or edit (the webhook URL masked on read)
    OpenBowerSignalWire,
    OpenBowerSignalListResponse,
    OpenBowerSignalMutationResponse,
    OpenBowerSignalCreate,
    OpenBowerSignalImport,
    OpenBowerSignalEdit,
    OpenBowerSignalInUseResponse,
    # Which source kinds this server can poll, and which need setup
    SourceKindListResponse,
    # Watch read + write
    WatchView,
    WatchMutationResponse,
    WatchListResponse,
    WatchInput,
    WatchChangeInput,
    WatchChangeResponse,
    WatchActionMutationResponse,
    WatchActionRunView,
    WatchActionRunListResponse,
    WatchActionDeliveryView,
    WatchActionDeliveryListResponse,
    WatchRunSummary,
    # Where posts got to across an account's watches, and the range's figures
    ActivityListResponse,
    ActivitySeries,
    ActivitySummary,
    BowerConnectExisting,
    BowerConnectNew,
    BowerConnectStepNotSavedResponse,
    BowerConnectResponse,
    # What a step's input map can name (the item's fields, earlier steps' outputs)
    StepInputsResponse,
    StepInUseResponse,
    # Moving a step to another place in its chain, and its refusal
    StepMoveInput,
    StepOutOfOrderResponse,
    # A step's Send a test (the step as its form would save it) and its answer
    StepTestInput,
    StepTestResponse,
    # Backfill (re-run an action over the previous step's passes)
    BackfillPreview,
    BackfillJob,
    BackfillListResponse,
    # Per-kind action config + result (the opaque `config`/`result` blobs,
    # typed; the kind -> config map itself lives server-side in the registry)
    SemanticFilterConfig,
    SemanticFilterResult,
    ExtractConfig,
    ExtractResult,
    LogConfig,
    LogResult,
    WebhookConfig,
    WebhookResult,
    BowerConfig,
    BowerResult,
    # Source specs (a discriminated union; also reached via SourceFields.spec)
    RedditSubredditSourceSpec,
    RssSourceSpec,
    HackerNewsFeedSourceSpec,
    HackerNewsCommentSourceSpec,
    TwitterSearchSourceSpec,
    # Engine + telemetry status
    EngineStatus,
    EngineListResponse,
    TelemetryState,
    # Auth identity (the shared user shape; token/device shapes stay client-specific)
    AuthUser,
    # Public instance facts (deployment mode)
    InstanceInfo,
]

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
    }
)

# Client-authored request roots. The schema emits everything in serialization
# mode; the mode-parity guard walks the $ref closure of these (so a nested shape
# like EngineSpec under ExtractConfig is covered too) and fails if a model's
# validation-mode and serialization-mode shapes ever diverge. For the per-kind
# configs and SourceInput that mirrors what the server actually validates the
# blob against; for the outer envelopes (which the server accepts via DRF, not
# by pydantic-validating the whole envelope) it's a self-consistency check that
# the emitted request shape matches the model's own validation shape.
INPUT_MODELS = [
    FeedInput,
    FeedChangeInput,
    WebhookInput,
    WebhookTestInput,
    ConnectionInput,
    ConnectionCheckInput,
    OpenBowerSettings,
    OpenAICompatSettings,
    WatchInput,
    WatchChangeInput,
    SemanticFilterActionInput,
    ExtractActionInput,
    LogActionInput,
    WebhookActionInput,
    StepMoveInput,
    StepTestInput,
    BowerActionInput,
    BowerConnectExisting,
    BowerConnectNew,
    # The plugin fallback input member (+ its open PluginConfigBlob, pulled in by ref):
    # in the parity guard for symmetry with the built-in members above, so a future
    # alias / computed field on it can't slip the validation-vs-serialization check.
    PluginActionInput,
    SourceInput,
    SourceSetPayload,
    SourceBatchInput,
    SourceRemoveInput,
    CuratedFeedConfig,
    SemanticFilterConfig,
    ExtractConfig,
    LogConfig,
    WebhookConfig,
    RedditSubredditSourceSpec,
    RssSourceSpec,
    HackerNewsFeedSourceSpec,
    HackerNewsCommentSourceSpec,
]
