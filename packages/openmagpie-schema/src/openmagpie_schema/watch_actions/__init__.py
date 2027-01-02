"""Per-kind WatchAction config + result contracts (the tight shapes behind the
`config` / `result` JSON columns on WatchAction / WatchActionRun).

SHARED, zero-Django source of truth. The DB columns store the PURE kind-specific
dict (no discriminator nested) ; these are the strict models the server
validates a `config` against at the API write boundary, and the strict
`result` the runner writes when it persists a run. On the wire they are carried
as discriminated unions keyed by `kind` (`watch/_nodes.py` / `watch/_node_inputs.py` for the action config,
`watch/_runs.py` for the run result). Settings-coupled policy
(engine kind registered, threshold bounds beyond the structural gt/le,
SSRF on webhook URLs) lives server-side (`watches.policy`), not here.

`kind` is NOT a field on these configs ; it lives one level up (the
WatchAction.kind column + the write envelope's `kind`), and the server's
`watches.registry` maps `kind -> config class` to validate the blob. So
the persisted `config` is the PURE kind-specific shape, no discriminator
nested inside it. Mirrors how `feeds` keeps `Feed.kind` off `Feed.data`.

A package, one module per concern (mirrors the core-side `watches/actions/`); the
imports below are the authoritative module list. Adding / removing a kind is a
pure-Python change (no `choices=` on the column, no migration) ; import the public
names from here, not the submodules.
"""

from ..masking import SecretNotKeptError
from ._delivery import DeliveryCadenceFields, DeliveryConfigBase, DeliveryItemFields
from ._engine import ENRICHMENT_STATUS_KEY, EngineActionConfigBase, EngineSpec, ExternalContentStatus
from ._inputs import (
    INPUT_KEY_MAX_LENGTH,
    INPUT_MAP_MAX_ENTRIES,
    MISSING_INPUTS_KEY,
    InputKey,
    InputRef,
    ItemFieldName,
    MissingInput,
    MissingReason,
    StepOutput,
    result_with_missing,
    step_outputs,
)
from ._webhook_auth import ApiKeyAuth, BasicAuth, BearerAuth, WebhookAuth
from ._webhook_target import WebhookTarget
from .base import ActionResource, OutputFieldsConfigBase, WatchActionConfigBase, WatchActionConfigSummary
from .bower import (
    BOWER_REFUSAL_MAX_LENGTH,
    BowerConfig,
    BowerPush,
    BowerResult,
    BowerRow,
)
from .extract import (
    EXTRACT_STATUS_KEY,
    ExtractConfig,
    ExtractField,
    ExtractResult,
    ExtractStatus,
)
from .log import LogConfig, LogResult
from .semantic_filter import ScoreScale, SemanticFilterConfig, SemanticFilterResult
from .slack import (
    SLACK_FIELDS_MAX,
    SLACK_MESSAGE_MAX,
    SlackChannelRecipient,
    SlackConfig,
    SlackField,
    SlackRecipient,
    SlackResult,
    SlackUserRecipient,
)
from .webhook import (
    WebhookConfig,
    WebhookItem,
    WebhookPayload,
    WebhookResult,
    WebhookSource,
    WebhookWatchRef,
    WebhookWindow,
)

__all__ = [
    "BOWER_REFUSAL_MAX_LENGTH",
    "ENRICHMENT_STATUS_KEY",
    "EXTRACT_STATUS_KEY",
    "INPUT_KEY_MAX_LENGTH",
    "INPUT_MAP_MAX_ENTRIES",
    "MISSING_INPUTS_KEY",
    "SLACK_FIELDS_MAX",
    "SLACK_MESSAGE_MAX",
    "ActionResource",
    "ApiKeyAuth",
    "BasicAuth",
    "BearerAuth",
    "BowerConfig",
    "BowerPush",
    "BowerResult",
    "BowerRow",
    "DeliveryCadenceFields",
    "DeliveryConfigBase",
    "DeliveryItemFields",
    "EngineActionConfigBase",
    "EngineSpec",
    "ExternalContentStatus",
    "ExtractConfig",
    "ExtractField",
    "ExtractResult",
    "ExtractStatus",
    "InputKey",
    "InputRef",
    "ItemFieldName",
    "LogConfig",
    "LogResult",
    "MissingInput",
    "MissingReason",
    "OutputFieldsConfigBase",
    "ScoreScale",
    "SecretNotKeptError",
    "SemanticFilterConfig",
    "SemanticFilterResult",
    "SlackChannelRecipient",
    "SlackConfig",
    "SlackField",
    "SlackRecipient",
    "SlackResult",
    "SlackUserRecipient",
    "StepOutput",
    "WatchActionConfigBase",
    "WatchActionConfigSummary",
    "WebhookAuth",
    "WebhookConfig",
    "WebhookItem",
    "WebhookPayload",
    "WebhookResult",
    "WebhookSource",
    "WebhookTarget",
    "WebhookWatchRef",
    "WebhookWindow",
    "result_with_missing",
    "step_outputs",
]
