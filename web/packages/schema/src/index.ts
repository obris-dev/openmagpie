// Public surface of the generated contract. `generated.ts` holds the full
// contract (every wire shape); this file re-exports the pieces the web app
// consumes today. Add exports here as screens start using more of the contract.

export { AuthUserSchema } from "./generated";
export type { AuthUser } from "./generated";

export { DeploymentModeSchema, InstanceInfoSchema } from "./generated";
export type { DeploymentMode, InstanceInfo } from "./generated";

// Activity across an account's watches: its lists, the range's figures and
// the figures over time.
export {
  ActivityFiguresSchema,
  ActivityItemSchema,
  ActivityListResponseSchema,
  ActivityPointSchema,
  ActivityRowStatusSchema,
  ActivitySeriesBucketSchema,
  ActivitySeriesSchema,
  ActivitySetupSchema,
  ActivityStepSchema,
  ActivitySummarySchema,
  ActivityWatchSchema,
} from "./generated";
export type {
  ActivityFigures,
  ActivityItem,
  ActivityListResponse,
  ActivityPoint,
  ActivityRowStatus,
  ActivitySeries,
  ActivitySeriesBucket,
  ActivitySetup,
  ActivityStep,
  ActivitySummary,
  ActivityWatch,
  ActivityWatchFigures,
} from "./generated";

export {
  FeedItemListResponseSchema,
  FeedItemWireSchema,
  FeedListItemSchema,
  FeedListResponseSchema,
  FeedViewSchema,
  FeedWireSchema,
  SourceListResponseSchema,
  SourceWireSchema,
} from "./generated";
export type {
  FeedItemListResponse,
  FeedItemWire,
  FeedListItem,
  FeedListResponse,
  FeedView,
  FeedWire,
  SourceListResponse,
  SourceWire,
} from "./generated";

// Feed writes: create / edit, pause / resume, and a feed's sources added,
// removed and moved.
export {
  CuratedFeedConfigSchema,
  FeedChangeInputSchema,
  FeedChangeResponseSchema,
  FeedInputSchema,
  FeedInUseResponseSchema,
  FeedMutationResponseSchema,
  SourceBatchInputSchema,
  SourceCheckResponseSchema,
  SourceCheckRowSchema,
  SourceCheckStatusSchema,
  SourceInputSchema,
  SourceRemoveResultSchema,
  SourceSeekResultSchema,
  SourceKindListResponseSchema,
  SourceKindStatusSchema,
} from "./generated";
export type {
  CuratedFeedConfig,
  FeedChangeInput,
  FeedChangeResponse,
  FeedInput,
  FeedInUseResponse,
  FeedMutationResponse,
  SourceBatchInput,
  SourceCheckResponse,
  SourceCheckRow,
  SourceCheckStatus,
  SourceInput,
  SourceRemoveResult,
  SourceSeekResult,
  SourceKindListResponse,
  SourceKindStatus,
} from "./generated";

// The server's engines and their models (a step's Model choice).
export { EngineListResponseSchema } from "./generated";
export type { EngineListResponse, EngineStatus } from "./generated";

// Each built-in step kind's role and whether it can send a test.
export { ACTION_KIND_FACTS } from "./generated";

// Watches: the list, one watch with its steps (each kind's config) and feeds,
// and a step's runs (each kind's result).
export {
  BowerConfigSchema,
  BowerConnectNewSchema,
  BowerConnectResponseSchema,
  BowerConnectStepNotSavedResponseSchema,
  BowerResultSchema,
  DeliveryCadenceSchema,
  ExternalContentStatusSchema,
  ExtractConfigSchema,
  ExtractResultSchema,
  InputRefSchema,
  LogConfigSchema,
  LogResultSchema,
  NewSignalColumnSchema,
  SemanticFilterConfigSchema,
  SemanticFilterResultSchema,
  SlackConfigSchema,
  SlackResultSchema,
  StepInputsResponseSchema,
  StepMoveInputSchema,
  StepOutOfOrderResponseSchema,
  StepTestInputSchema,
  StepTestResponseSchema,
  WatchActionDeliveryStateSchema,
  WatchActionKindSchema,
  WatchActionRunListResponseSchema,
  WatchActionRunStateSchema,
  WatchActionRunViewSchema,
  WatchActionMutationResponseSchema,
  WatchActivityWindowSchema,
  WatchChangeInputSchema,
  WatchChangeResponseSchema,
  WatchInputSchema,
  WatchListResponseSchema,
  WatchMutationResponseSchema,
  WatchRunSummarySchema,
  WatchViewSchema,
  ApiKeyAuthSchema,
  BasicAuthSchema,
  BearerAuthSchema,
  WebhookConfigSchema,
  WebhookMethodSchema,
  WebhookResultSchema,
} from "./generated";
export type {
  BowerConfig,
  BowerConnectResponse,
  BowerConnectStepNotSavedResponse,
  DeliveryCadence,
  ExternalContentStatus,
  ExtractConfig,
  ItemFieldOption,
  LogConfig,
  PluginRunWire,
  SemanticFilterConfig,
  SlackConfig,
  StepInputsResponse,
  StepMoveInput,
  StepOutOfOrderResponse,
  StepOutputsOption,
  StepTestInput,
  StepTestResponse,
  WatchActionDeliveryWire,
  WatchActionKind,
  WatchActionRunListResponse,
  WatchActionRunState,
  WatchActionRunView,
  WatchActionMutationResponse,
  WatchActivityWindow,
  WatchChangeInput,
  WatchChangeResponse,
  WatchInput,
  WatchListResponse,
  WatchMutationResponse,
  WatchRunJourneyStep,
  WatchRunSummary,
  WatchStepRunCounts,
  WatchView,
  WatchWire,
  WebhookConfig,
  WebhookMethod,
} from "./generated";

// A step's input (a value of its `fields` / `columns` map): an item field by
// name, or another step's output (`{step, field}`).
export type { InputRef } from "./generated";

// What uses a saved resource a step points at (a saved webhook or signal):
// its Used by, the shape each kind's in-use delete refusal extends.
export { ResourceUsedByResponseSchema } from "./generated";
export type { ResourceUse, ResourceUsedByResponse } from "./generated";

export {
  WebhookInputSchema,
  WebhookInUseResponseSchema,
  WebhookListResponseSchema,
  WebhookMutationResponseSchema,
  WebhookTestInputSchema,
  WebhookTestResponseSchema,
  WebhookWireSchema,
} from "./generated";
export type {
  WebhookInput,
  WebhookInUseResponse,
  WebhookListResponse,
  WebhookMutationResponse,
  WebhookTestInput,
  WebhookTestResponse,
  WebhookWire,
} from "./generated";

// An account's connections (Settings | OpenBower, Settings | LLM): read
// masked, written by kind and settings, checked with the service, an LLM's
// status as last checked (Check now, and each of a kind's for Settings |
// Slack, with its workspace); Slack's settings and the link that makes its
// app; the coded 409s: a request needing one
// it can't use, a delete of one in use (a delete of the default shows the
// server's words, as any other coded refusal of a delete).
export {
  ConnectionCheckInputSchema,
  ConnectionCheckResponseSchema,
  ConnectionInputSchema,
  ConnectionKindSchema,
  ConnectionListResponseSchema,
  ConnectionMutationResponseSchema,
  ConnectionNeededResponseSchema,
  ConnectionProblemSchema,
  ConnectionStatusItemSchema,
  ConnectionStatusListResponseSchema,
  ConnectionStatusResponseSchema,
  ConnectionWireSchema,
  LLMConnectionInUseResponseSchema,
  OpenAICompatSettingsSchema,
  ReasoningEffortSchema,
  SlackAppResponseSchema,
  SlackConnectionInUseResponseSchema,
  SlackSettingsSchema,
} from "./generated";
export type {
  ConnectionCheckInput,
  ConnectionCheckResponse,
  ConnectionInput,
  ConnectionKind,
  ConnectionListResponse,
  ConnectionMutationResponse,
  ConnectionNeededResponse,
  ConnectionProblem,
  ConnectionStatusItem,
  ConnectionStatusListResponse,
  ConnectionStatusResponse,
  ConnectionWire,
  LLMConnectionInUseResponse,
  ReasoningEffort,
  SlackAppResponse,
  SlackConnectionInUseResponse,
  SlackSettings,
} from "./generated";

// An account's saved OpenBower signals (Settings | OpenBower): read with the
// webhook URL masked, created in OpenBower by name and columns, imported by
// name and URL, edited by what changes.
export {
  BowerColumnTypeSchema,
  OpenBowerSignalColumnSchema,
  OpenBowerSignalColumnSpecSchema,
  OpenBowerSignalCreateSchema,
  OpenBowerSignalEditSchema,
  OpenBowerSignalImportSchema,
  OpenBowerSignalInUseResponseSchema,
  OpenBowerSignalListResponseSchema,
  OpenBowerSignalMutationResponseSchema,
  OpenBowerSignalWireSchema,
} from "./generated";
export type {
  BowerColumnType,
  OpenBowerSignalColumn,
  OpenBowerSignalColumnSpec,
  OpenBowerSignalCreate,
  OpenBowerSignalEdit,
  OpenBowerSignalImport,
  OpenBowerSignalInUseResponse,
  OpenBowerSignalListResponse,
  OpenBowerSignalMutationResponse,
  OpenBowerSignalWire,
} from "./generated";
