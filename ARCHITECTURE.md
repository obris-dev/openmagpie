# ARCHITECTURE.md

How code in this repo is shaped, across core, the CLI and the web. Each rule
says what to do and points at code that does it. The per-app mechanics live
in [apps/core/AGENTS.md](apps/core/AGENTS.md),
[apps/cli/AGENTS.md](apps/cli/AGENTS.md) and [web/AGENTS.md](web/AGENTS.md);
the UI's rules live in [web/packages/ui/DESIGN.md](web/packages/ui/DESIGN.md).
Core paths are under `apps/core/`; the rest are from the repo root. Where the
code doesn't follow a rule yet, the rule names the gap and the change that
closes it.

When a review or a conversation settles a new principle, add it here in the
same change.

## Truth and state

- **One truth per fact.** A fact has one owner, and every decision reads it
  there: a paused watch is `Watch.is_active`, read where work is picked up
  (`watches/services/runs/_drain.py`), never a state copied onto each run. A
  stored copy is allowed when one writer keeps it (or several, each fenced as
  below) and it is either a record of
  a moment (the threshold a run was judged by, a signal's columns as OpenBower
  last listed them) or a projection written in the same write as its source (a
  step's `resource_kind` / `resource_id` from its config, a webhook's masked
  `shown`). A decision never reads a copy in place of its owner.
- **A record with several writers: each writes only what it knows, fenced
  on the row's version.** What an outside service last reported
  (`Connection.reported`) is written by a check, an edit's check and a run.
  Only a full look writes what a partial observer can't see (a check lists
  an LLM's models; a run only learns whether it answered). It's written in
  its row's insert or by a column-only update that leaves the row's version
  alone, conditional on the version its writer read (`updated_at`) and,
  where a writer changes only part of it (a run's mark), on a column every
  other write moves (`report_due_at`), never on the record itself
  (`integrations/services/_connection/_report.py`). What orders the work
  that keeps it (`report_due_at`) is its own column, never read as the
  record. An edit made meanwhile always keeps its own, and a lost write
  costs one more look, never a wrong decision: the record decides nothing,
  with two exceptions, each refusing nothing when the record can't say. A
  step save refuses a new model choice that its connection's last complete
  list doesn't hold, since that run would fail anyway
  (`ResourcesMixin.model_refusal`). An edit refuses settings that reach
  another account at their service than the one its connection's last
  check reached (its report's `service_id()`, a Slack workspace), since its
  steps' recipients are that account's
  (`integrations/services/_connection/_account.py`). A choice nobody changed always
  saves, and a list that can't say refuses nothing. A model belongs to its
  LLM: a changed model names its connection, and only "no model" follows
  the default.
- **Separate stores are written as separate databases.** No transaction
  spans them and the happy path never leans on cleaning up after itself: write
  the store that can be left over harmlessly first (a secret before the row
  that points at it), and update in place when only one store changes
  (`vault/services/_owned.py`, `SecretOwnerWrites`).
- **Work is bounded by what's due when it starts.** A pass handles the work
  due at its start and ends; a continuous worker is its own design, never a
  loop grown inside a pass (`process_due_runs`).

## Kinds

- **Generalize at the second kind.** Code that's generic over kinds (a shared
  operation, a table of kinds, a protocol) is written when the second kind
  arrives, and from then on every kind uses it rather than a copy
  (`ResourceUsedBy` and `ResourceDeleteOperation` in
  `watches/operations/resource_steps.py`, over the schema's `ActionResource`,
  shared by saved webhooks, saved signals and LLM and Slack connections; the
  connections as a step's resource are one `ConnectionResources` over their
  kind). Stored and wire shapes name
  their kind from the first (`Connection.kind`, a `ConnectionKind`), so a
  second kind is additive and an older client can read around
  it. A kind is what the thing is for, not how it's reached: one thing
  reached several ways is one kind whose variant is in its settings (an LLM
  connection's `api`, `CONNECTION_KINDS` in the schema), so rules over the
  kind (one default LLM) hold for every variant. Glue that only names its
  kind stays per kind (`_signal_resource`, each app's Used by view). Nothing else is built for a kind that doesn't exist
  yet. How many of a kind an account keeps, and whether one is
  its default, is one value in its entry (`cardinality` in
  `CONNECTION_KINDS`: one, several, or several with a default), and the
  database's rules name no kind (unique by account, kind and name; one
  default per account and kind), so another kind needs no new rule.
- **All kinds in one table, each entry handed whole.** Everything known about a
  kind is one entry in one table, and code takes the kind's entry (or its key,
  to look the entry up) rather than its fields passed one by one, so a new kind
  is one entry: the step kinds' `ACTION_KINDS` (the schema's `watch/_kinds.py`,
  which the server, the CLI and, through the contract's `x-action-kinds`, the
  web read), `_KIND_SPECS` (`watches/services/watches/_resource_kinds.py`), the
  step form registry `STEP_EDITORS`
  (`web/apps/app/src/app/(app)/watches/_components/step-forms/index.tsx`), the
  web's resource kinds (`web/apps/app/src/app/_lib/resource-kinds.ts`). Each
  table is held to its enum: by its type where the language can
  (`STEP_EDITORS: Record<WatchActionKind, ...>`), by guards at import
  (`ACTION_KINDS` and the step unions, `watch/_kinds.py`), else by a test
  (`test_every_resource_kind_has_a_spec`). A connection kind is its
  `CONNECTION_KINDS` entry (the schema's `connection_kinds.py`), read for its
  outbound rules, the class its check answers and the resource kind a step
  names it as (which keys its `_KIND_SPECS` entry). Its check sits beside
  it, one per settings model (`_CHECKS`, `integrations/operations/check.py`),
  held to every model the entries name by a test. The web reads a kind's
  label, cardinality, account noun, check answer and step resource from the
  contract's `x-connection-kinds`, each checked at codegen against the
  contract's enums (`x-connection-cardinalities`, and `x-action-roles` for
  the step kinds), and keeps its own words and page for a kind an account
  keeps several of and a step names in two tables typed over those kinds
  (`CONNECTION_KINDS_WEB`, `CONNECTION_PAGES`, each drawer pinned to its
  kind), read by one Settings page (`settings/[kind]`). The web's resource
  kinds are one table keyed by the server's resource kind (`RESOURCE_KINDS`,
  held by `satisfies Record<ActionResourceKind, ResourceKind>`).
- **An unexpected kind fails loudly.** Logic or a write over our own kinds or
  states raises on one it doesn't handle, through the shared preflight check
  where there is one (`SourceService._assert_curated` in
  `feeds/services/sources.py`, `_spec` in
  `watches/services/watches/_resource_kinds.py`), never a quiet `if ...: return` or
  a catch-all `else` that does nothing. A read of something a newer version
  wrote degrades instead (below).
- **Different things are different models.** Each kind of thing an account
  saves, with its own fields and lifecycle, is its own model (`Webhook`,
  `OpenBowerSignal`, `Connection`), never a row in one table of unrelated
  things told apart by a kind column. Variants of one thing are one model with
  a `kind` and a typed blob (`Connection` per service, `WatchAction` per step
  kind; [apps/core/AGENTS.md](apps/core/AGENTS.md), "Typed-blob pattern").

## Boundaries

- **Dependencies point one way.** An app that owns records never imports the
  apps that use them from its models, services or operations; only its views
  call a consumer's operations (`webhooks/views.py` and
  `integrations/openbower/views.py` call `ResourceDeleteOperation`). When a
  consumer treats several owners' records alike, it states what it needs as a
  `Protocol` they meet (`ResourceService[Row]` in
  `watches/services/watches/_resource_kinds.py`); a call into one owner uses that
  owner's own API and types (`SignalPush` and its `PushTarget`). A guard over
  what uses a record lives with the consumer
  (`watches/operations/resource_steps.py`). Feeds' guard and Watches tab
  (`feeds/operations/delete.py`, `feeds/operations/watches.py`) still import
  `watches` and move into `watches/operations/`.
- **An integration owns its outside service.** Its API, shapes, errors and
  checks live in `integrations/<service>/`; other apps use its normalized
  shapes ([apps/core/AGENTS.md](apps/core/AGENTS.md), "Integrations").
- **Trust the receiving service with what it decides.** A save doesn't refuse
  what the service the data goes to judges of its own data: whether a value
  fits its column (a wrong mapping shows as a failed run with that service's
  reason) or a column its signal no longer has (OpenBower skips it), with the
  one exception of an LLM step's new model choice (above, "One truth per
  fact"). Our own checks always stay ours:
  where we connect (the outbound policy), account scope, our own rows.
- **An outside address is kept, shown and judged as typed.** Where it's
  dialed is worked out at connect time from this deployment's settings
  (`integrations/openai_compat/reach.py`: localhost at `LLM_LOCALHOST_ALIAS`),
  never stored; the outbound policy judges the typed address, the pinned
  connection the dialed one.
- **Our rules live on our server.** The server enforces each of its rules, and
  a fix to one lands there, never in one client only. A client checks early
  only from the shared contract (the web's generated zod) or a subset of the
  server's rule, never refusing what the server accepts; the CLI checks
  through the server's dry run.
- **The server's words name no client's command or page.** A refusal carries
  a code, the fields it's about, and plain words saying what's wrong and what
  to do when every client does it the same way; each client adds its own
  command (the CLI) or link (the web) (`ConnectionNeededResponse`). The words
  that still name a Settings page (`_KIND_SPECS`'s `gone_message`, the saved
  webhook's and signal's run words in `run_messages`, which a step's test
  shows too) are still to be reworded.
- **An older client degrades and says to upgrade; it doesn't negotiate.** The
  parts of the contract meant to grow, a step's settings and open enums, read
  what a client can't parse as unreadable (`config_unreadable`) instead of
  failing; any other shape a client can't parse fails with the upgrade
  message. A save from a client that would drop a setting it can't see is
  refused (`client_outdated`). No feature flags between client and server.

## Code shape

- **A class per job, owning its own shape.** Services, operations and
  outside clients are classes (`OpenBowerClient`), and each owns its shape:
  `SecretBox` (`vault/box.py`) seals strings and never picks a stored format,
  which the service that stores them owns.
- **A write readies its own input.** What a save needs done to what it
  saves (a kind's save hook: a Slack step's recipient named) is done by the
  service write itself, first thing, never left to each caller
  (`SavePrepMixin.prepared`, called by `WatchActionService.add` /
  `set_config` and `WatchService.create` / `update`).
- **Pass ids, not objects, when the object isn't read.**
  `ResourceDeleteOperation(account_id, resource)` takes ids; a helper takes
  the object only when it reads its fields.
- **Shared row methods live in one mixin**, not repeated per service
  (`ResourceRowsMixin`, `common/resource_rows.py`).
- **Names say what a thing is.** `resource`, not `destination` or "saved
  resource"; a call site names its kind (`_signal_resource`,
  `_webhook_resource`); a pointer is `<thing>_id`. Code says item where the UI
  says post ([apps/core/AGENTS.md](apps/core/AGENTS.md), "Naming in code"),
  and a fix to UI words never renames a field, type or identifier.
- **Words a person reads live in one place.** A setting's name in messages is
  in the schema (`FIELD_WORDS`, `OPENBOWER_SIGNAL_FIELD_WORDS`), the web's
  shared words in one module (`web/apps/app/src/app/_lib/signal-columns.ts`);
  a message says what's wrong, never how the feature works (DESIGN.md,
  "Words").

## Changes

- **Each PR is a slice that works when merged**, end to end, under about a
  thousand lines; no PR that only prepares for a later one.
- **Do it right rather than merge an odd pattern.** A shape that needs a
  workaround to fit is replaced in the PR that finds it, not carried.
- **A PR's description matches its code** after every change to the PR.
- **Examples in the repo are generic** (`openmagpie.example.com`), never
  someone's own setup.
