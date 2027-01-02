# core/AGENTS.md

Conventions for the Django backend. Cross-cutting rules live in [../AGENTS.md](../AGENTS.md).

## Layout

```
core/
  common/          BaseModel (ULID PK + timestamps), ULIDField, locks + lease renewer, db ceilings, /healthz + /v1/instance views, ResourceRowsMixin (`resource_rows.py`: an account's rows by id and the two locks a step's pointer at one needs, for each saved thing a step points at)
  accounts/        User (email login), Account, UserProfile + services/
  auth_api/        DRF auth surface: signup / login / refresh / logout / me + tokens/* + device-sessions/*; AccountsOffered (permissions.py)
  sources/         Connectors (RedditSubRedditConnector, ...) + SourcePayload hierarchy + per-(source,kind) registry
  feeds/           Feed + Source + FeedItem + FeedCleanup models, poll orchestrator, item log
  engine/          Engine Protocol + OpenAICompatEngine + registry (`engine_for`: the engine bound to the account's default LLM connection, `engine.connection_engine.ConnectionEngine`, whose calls keep what they learn on its connection's report) + operations/engine_list.py (`/v1/engines` and `engine_status`, a check of the default kept as its report)
  watches/         Watch + WatchFeed + WatchPath + WatchAction + WatchActionRun + WatchActionDigestWindow + WatchActionDelivery + WatchActionBackfill
  webhooks/        Webhook (an account's saved webhook: name + target, the target in the vault, `shown` its masked copy for reads) + WebhookService + the test send
  vault/           Secret (one secret value an account keeps, sealed at rest; what holds it points at it by id) + SecretService (the only place one is created, replaced, opened or discarded; `SecretOwnerWrites` the owners' writes and `read_owned_secret` a send's read of one, the row read again on a miss) + box.py (SecretBox: the Fernet seal and the boot-time key read) + owners.py (which secret each owner app's rows point at, for the sweep) + rotate_secrets + clean_orphaned_secrets
  integrations/    working with the services outside OpenMagpie. The app keeps Connection (what an account keeps to reach a service: one OpenBower server + API key, and any number of LLMs (kind `llm`, the API it speaks in its settings' `api`: an address, a key when it takes one, a default model), each named, one the default, and any number of Slack workspaces (kind `slack`: a Slack app's bot token, Slack's API address preset), each named for its workspace unless given a name, none the default (a kind's `cardinality` in the schema's `CONNECTION_KINDS`: one, several, or several with a default; the rules in services/_connection/_rules.py); settings in the clear, secrets in the vault) and OpenBowerSignal (a signal the account saved: its name, OpenBower's id, the webhook URL's origin in the clear and the URL in the vault, its columns as OpenBower listed them) + ConnectionService (services/: `usable(kind)`, the account's connection of a kind it keeps one of, ready to call its service, or `ConnectionNeeded`; `usable_llm(connection_id)` the account's LLM connection a step names, or its default, which `engine.registry` builds its engine from; `ConnectionResources` (services/_connection/_resources.py), the connections of a kind a step names (LLM, Slack) as its resource: its rows by id and the two locks, `common.resource_rows`'s; `reports`, what each connection's service last reported (services/_connection/_report.py: whether it answered and, per kind, what it lists, as its kind's report in the schema's `connection_reports` (`LLMReport`: plus its models; `SlackReport`: plus its workspace's name and id), kept on the row (`reported`, its time its own `reported_at`; `report_due_at` the background pass's order alone; written column-only so an edit never reads as changed, each write fenced on the `updated_at` its writer read), written for the kinds that keep one (`report` in `CONNECTION_KINDS`, the LLM's and Slack's) by a save's check, a run that can't reach its LLM or reaches it again (`engine.ConnectionEngine`), Check now, `engine_status` and the background pass, a check in flight holding `common.locks.connection_check_lock`; a record, never a decision, but for a step save's new model choice, refused when its connection's complete list doesn't hold it, and an edit's Slack token, refused when it's for another workspace than its report's)) + the check, picking each kind's (operations/check.py) + the background pass checking the connections of each kind that keeps a report whose turn has come (`report_due_at`: a new one at once, then 15 minutes after each check), soonest due first (`ConnectionService.Global.due_for_check`), at most 50 a pass (operations/check_due.py, `check_due_connections`) + `api.connection_needed` (the coded 409 any view answers `ConnectionNeeded` with) + /v1/connections. A package per service, the only code that knows it: openbower/ = services/client.py (`OpenBowerClient`: every call to its API, each checked against the outbound policy and sent through `common.safe_http.guarded_request`; its errors in exceptions.py) + services/signals/ (`OpenBowerSignalService`: the saved signals in `_service.py`, make one in OpenBower and save it (`create`, its dry run checking the name and the connection; its caller says what to do with a signal OpenBower may have made, `NextStep`), import by webhook URL (`import_signal`, its checks before OpenBower is asked `check_import`), the saved signal a URL pushes to (`saved_for`), a name free for a default (`free_name`), list, rename, a rotated URL for the same signal, refresh columns, delete; and in `_openbower_api.py`, what OpenBower says of any: `create_in_openbower` with the account's connection (its answer checked, `CreatedSignal`), read an existing one's columns and match them to item fields (no connection needed); every refusal translated into `ConnectionNeeded` or a `SignalError`, naming its field; and in `_resource.py`, a saved signal as a step's resource: its rows by id and the two locks, `common.resource_rows`'s, and its URL as a push reads it) + views.py / urls.py / serializers.py (`/v1/openbower/signals`) + api.py (`signal_refused_by_field`: a `SignalError` as a 400, or a 502 when OpenBower is at fault, for any view that calls it; `SignalNotFound` and the view base for `/v1/openbower/signals/<id>`; the shared `CallsOutThrottled` is the app's `api.py`) + operations/check.py (its connection's check) + columns.py (item fields -> column types, matching; its own `FilledColumn`, which each endpoint answers in its own wire model) + services/signal_push.py (`SignalPush`: a push to a signal end to end on OpenBower's side, from a `PushTarget` a step hands it (`SavedSignalTarget` | `WebhookUrlTarget`, matched exhaustively): a saved signal's URL read from the vault and checked, or one given as is; the body, the answer as a run result, what a refusal means (`PushRefusal`); a push that can't be sent is `PushUnavailable` with its reason) + push_protocol.py (OpenBower's push protocol, translated both ways for a step: `body_for` our items into its push body, with its caps and headers; `run_result` its answer into the run's result, OpenBower's words kept except for rows that don't fit (`ROWS_INVALID`); `sent_cells` a sent row read back; `url_refused` a status saying the URL no longer works); slack/ = services/client.py (`SlackClient`: `auth.test`, `conversations.list`, `conversations.info`, `users.list` and `users.info`, each checked against the outbound policy and sent through `common.safe_http.guarded_request`; `read_answer` reads any Web API answer, a 200 with `ok: false` being a refusal; its errors in exceptions.py, their words in words.py) + operations/check.py (its connection's check: the workspace, the scopes `NEEDED_SCOPES`, and for an edit a token for another workspace refused) + services/connection.py (`slack_settings`: a saved Slack connection read for a call through it, why it can't be as `SlackConnectionUnavailable`) + services/post.py (`SlackPost`: a Slack step's post to a channel or user, its target from the connection, its body, its answer read as `PostRefusal`, a refused token making the connection due for a check) + operations/names.py (`SlackNamesOperation`: the names a save keeps for its Slack steps' recipients, by each one's kind one `conversations.info` a channel or `users.info` a user, within a budget, best effort; one Slack says is gone as `gone`) + message.py (the Block Kit message: `SlackCard`, `SlackMessage`, `post_body`, and `card_lines` reading one card back from a sent body) + operations/listing.py (`SlackChannelsOperation`, `SlackUsersOperation`: the channels and users for a step's pickers, a refusal of the saved token as `ConnectionNeeded`, Slack not answering as `SlackUnavailable`) + views.py (`<id>/slack-channels`, `<id>/slack-users`, `/v1/slack/app`) + urls.py + manifest.yaml (the Slack app to create, its scopes the check's) + manifest.py (`create_app_url`: Slack's Create New App link with it filled in); openai_compat/ = an OpenAI-compatible LLM server: operations/check.py (an LLM connection's check), operations/models_list.py (its `GET <address>/models`), operations/nearby.py (the addresses near one it didn't answer at), reach.py (where its address is reached, `LLM_LOCALHOST_ALIAS`) and words.py (what a check and a run say about it)
  plugins/         extension system: Registry[T] + startup hook loader + multi-DB routing (see plugins/README.md)
  waitlist/        the marketing site's waitlist signup (`/v1/waitlist`, public)
  mailer/          outbound email: OutboundEmail rows, sent by `send_outbound_emails`
  telemetry/       anonymous, opt-out product telemetry: its mode (`/v1/telemetry`) and the heartbeat (see TELEMETRY.md)
  links/           URL shortener served on SHORTLINK_HOST only (host-swap middleware -> links.urls); ClickEvent stats
  conf/            settings (base, with local / selfhost / cloud overrides), urls, wsgi
```

A **Watch** is a subscription over a set of feeds plus an ordered chain of
**actions** run against each new feed item (a filter is one action kind, a
delivery is another). The `watches/` sub-structure:

```
watches/
  models/                 one file per model (Watch, WatchFeed, WatchPath, WatchAction, WatchActionRun, WatchActionDigestWindow, WatchActionDelivery, WatchActionBackfill)
  services/
    watches/              WatchService (+ _actions.py chain ops, _chain_inputs.py a submitted step's prior config and masked secrets, _chain_errors.py its lock, size and move-rank refusals, _chain_move.py ChainMoveMixin: move a step (`move`), _chain_place.py a watch's own step by id (and steps by id, `get_many`), where a new one goes and room for it, _lookup.py WatchLookupMixin: watches by id (`get_many`), _step_checks.py what a save of one step checks before its resource (`check_new_step`, `check_step_edit`: add / set_config and the OpenBower connect), _step_input_checks.py the input-map checks every chain change runs, _cursors.py where a watch starts reading, _feeds.py feeds <-> watches reads, _resource_steps.py WatchResourceStepsMixin: the watches with a step that points at a resource (a saved webhook or signal, an LLM or Slack connection, `ActionResource`), with their step counts, _resources.py ResourcesMixin on WatchActionService and _resource_kinds.py its kinds: see below, _save_prep.py SavePrepMixin: a save's steps readied by their kinds (`prepared`), _global.py cross-tenant)
    runs/                 WatchActionRunService + Global (_service.py enqueue / complete;
                          _drain.py cross-tenant drain and `claim_due`; _backfill_select.py BackfillSelectMixin: backfill
                          source-select + terminal-delete over a `present` Subquery; _counts.py
                          RunCountsMixin: a watch summary's per-step counts, finished vs queued;
                          _enqueue_many.py BatchEnqueueMixin: queue one step's runs over a stream of
                          items a chunk at a time, each run's prior run from `_priors` (blank only for
                          an item with no entry in the watch);
                          _activity.py AccountActivityMixin: Activity across the account's watches,
                          each outcome a fact about one run: the finished lists per (state, kind)
                          slice, entered from the runs with no prior run (`activity_page`,
                          `activity_counts`, and `_series.py`'s `activity_series`, one fold for the counts and the series); the time each
                          list pages by (`_paged_by`, `page_time`); a row's label from its run (`run_status`);
                          _series.py ActivitySeriesMixin: the figures over time (`activity_series`), each
                          bucket the instant its local hour or day starts, a zone both Python and the
                          database know (`series_zone`))
    activity_setup.py     ActivitySetupService: what an account has set up, for Activity's first-run guide
    backfills.py          WatchActionBackfillService (+ Global claim/reap) for the queued backfill jobs
    _run_batches.py       DigestBatchMixin (digest_batch / complete_batch / fail_batch)
    digest.py             WatchDigestWindowService (window open/close coordination) + Global
    deliveries.py         WatchActionDeliveryService (record / list) for the HTTP-call audit
    step_inputs.py        StepInputsService: what a step takes in, its config's `input_map()` (a delivery's `fields` /
                          `columns`: key -> an item field or another step's `{step, field}`, one of that step's
                          `output_fields`): `options` (what a map can name: every field the watch's items have, for
                          an OpenBower step only those a cell can hold, and the outputs of the steps that run before the one asking, each with its label and column type; GET /v1/actions/<id>/fields, and `options_for` a step not added yet, at `rank`) and `for_run` (each item's inputs when the
                          step runs: one query for the named steps' runs on the run's items, none when it names none;
                          an empty map takes the item as it is). The checks every chain change runs on the maps are
                          pure functions over the chain in services/watches/_step_input_checks.py (`problem`,
                          `check_add`, `check_edit`, `check_move`, `refuse_removal`, and the order rule
                          `gives_before` the fields lists use too), never a query into stored configs
    watches/_resources.py  ResourcesMixin on WatchActionService: what a step save checks of the resource it
                          points at (a delivery step's saved webhook or saved OpenBower signal, an LLM or a
                          Slack step's connection; where a step sends at send time is the action's, `HttpDeliveryAction.target`): apply_config (sets a step's config and
                          what it points at together: every write and the preview's row), resource_of (what a
                          config points at, no query), missing_resources (one read for a whole chain, before
                          anything is written, and a whole-watch dry run's), assert_resources (a single step's dry run), lock_step_resources / lock_chain_resources (a write's
                          check and its lock against a delete, the default LLM's too for a step that names none; a
                          whole chain's refusal sits under its step, `actions.N.config.webhook_id` / `signal_id` /
                          `connection_id` / `engine.model`), model_refusal (a new model choice its connection's last
                          list doesn't hold, asked of integrations' `LLMModelLists`; a whole chain's in its write against
                          the rows it reads under the lock, `assert_chain_models`, and in a dry run,
                          `preview_chain`, which also readies the steps and returns them), resource_names
                          (a read's names, one query per kind), each per kind of resource (`_resource_kinds.py`:
                          `_KIND_SPECS`, one `_KindSpec` each: its service, the config
                          field a refusal names, what a gone one is told, what a refused delete says to do first
                          (`in_use_fix`), the step kinds that run on a row as the default naming none
                          (`default_step_kinds`: steps on the default LLM run on the default connection), and
                          whether a row is the account's last, which only then waits on them (`is_last`,
                          `last_in_use_fix`); a kind with none raises; `resource_service` / `resource_in_use_fix` /
                          `resource_last_blockers` hand a guarded delete the kind's), a resource
                          matched by its kind and id. The step records it on `WatchAction.resource` (`resource_kind` +
                          `resource_id`, from the config's `resource()`)
    item_fields.py        WatchItemFieldsService: the fields a watch's items have (the source kinds in its feeds,
                          their payload classes' declared fields less the plumbing), for step inputs and, narrowed to
                          what a cell holds, OpenBower's columns
    bower_connect/        BowerConnectService: the watch's side of sending a step to an OpenBower custom signal, an
                          existing one (its webhook URL) or a new one, saved in Settings | OpenBower: which columns
                          (_resolve.py `columns_for`, by how the connect asks: `sourced` for columns named with their
                          sources, a step's output among them; `choose` for item fields; `default_columns` for a new
                          signal that names none), then two phases: every check of ours before OpenBower is called (the step `step_id`
                          names; the step's settings as its save will write them, through the step service's own
                          checks, `_step_checks.py`; what it can send read from `StepInputsService.options_for`;
                          the signal's own dry runs),
                          the signal made or read and saved, then the step added or pointed at it (`StepNotSaved`
                          carries the saved signal). Everything OpenBower-specific (making and saving, reading and
                          matching a signal, column types) is `integrations.openbower`'s; _errors.py has the connect's
                          own refusals
  actions/                EXECUTION registry: protocol.py (ONE Action interface: run(items, context) -> ActionResult
                          for every kind, uniform dispatch no branching ; OutboundActionResult adds the `outbound`
                          OutboundCall record), registry.py (kind -> impl; the kinds that send to a receiver, `delivery_action_for` (Send a test: an `HttpDeliveryAction`); the kinds that deliver, `delivery_kinds`, and those that filter, `filter_kinds`, from each kind's role, an `ActionRole` (`openmagpie_schema.watch_enums`): a built-in's from its `ACTION_KINDS` entry, a plugin's optional `role`, which `register` checks), the per-kind impls (semantic_filter.py /
                          extract.py / webhook.py / bower.py / slack.py / log.py) + shared bases (_engine_action.py the LLM kinds'
                          prepare, _delivery_action.py `HttpDeliveryAction` (the HTTP delivery kinds' run, on protocol.py's `DeliveryAction`, the base every delivery kind has, log included), _fetch.py / _external.py),
                          _config.py (load_typed). `HttpDeliveryAction` (webhook, bower, slack) loads the config, resolves where
                          it sends at send time (each kind's `target`: its own URL, or its resource's, read through
                          that resource's service; `TargetUnavailableError` errors the run), builds the body and
                          delivers; a step's Send test (operations/step_test.py) sends through the same `target`
                          and `body`, and reads the answer with `test_reading` when the kind asks
                          (`test_reads_answer`, OpenBower's and Slack's); a kind whose receiver refuses
                          in a 2xx answer reads it with its `answer_refusal` (Slack's), run and test alike.
                          Every step write readies its own input first, before any lock: `add`, `set_config`,
                          `WatchService.create` / `update` and the dry run's `preview_chain` call
                          `prepared` (services/watches/_save_prep.py, `SavePrepMixin`), which hands each
                          kind with a `prepare_for_save` its steps and their saved configs (Slack names its
                          recipients there); no caller calls it, and those writes never run inside an outer
                          transaction. Webhook emits one
                          self-describing payload (watch + window + per-item source), supports POST | PUT | PATCH, and
                          returns an OutboundActionResult so the operations layer logs a WatchActionDelivery per
                          call. Bower posts OpenBower's push envelope (a row per item) to a custom signal's webhook
                          URL through the integration (`SignalPush`: the step hands it a `PushTarget` and words its outcomes). Slack posts
                          one message of cards (a card per item: its title linked, then the step's `fields`, at most
                          `CARDS_MAX` a message) to `chat.postMessage` through its Slack connection
                          (`integrations.slack.services.post.SlackPost`, the message in `integrations/slack/message.py`).
                          All send through _http_delivery.py (the SSRF re-check, the call, the status
                          classification, and a kind's `answer_refusal`: a 2xx whose body refuses, Slack's
                          `ok: false`, errors or fails the run with its words, the call still logged).
  operations/             one-shot orchestrators: trigger.py, drain.py, digest_flush.py, advance.py (enqueue_next),
                          backfill.py (WatchBackfillOperation: re-run an action over the previous step's passes),
                          change.py (WatchChangeOperation: one watch PATCH, on / off, name, feeds; a start with
                          `occurred_since` also queues its first step over its feeds' items up to the start),
                          run_args.py (build_run_args: enrich runs+items+watch into ActionItem/ActionContext,
                          each item carrying its `inputs` from StepInputsService.for_run; window_bounds),
                          result_enforce.py (enforce_result_schema: shared by drain + digest flush),
                          result_missing.py (with_missing / missing_by_run: each run's own `missing` on its result),
                          send_test.py (`send_test`: the one test send, for every Send test; where and the words
                          for its outcomes a `SendTarget`, what reads the answer an `AnswerReader`, a step's own action
                          or `STATUS_ONLY`; a body read only when the reader asks, and then bounded, `ReadLimit`;
                          `TEST_THROTTLE_SCOPE`, the one rate every test shares), webhook_test.py
                          (WebhookTestOperation: Settings | Webhooks' Send test of a target, the sample item,
                          `sample_payload`, the status only), step_test.py (StepTestOperation: a receiver step's Send
                          test, through its `HttpDeliveryAction`'s `target` and `body`, the kinds that send one the action
                          registry's, `delivery_action_for`; from the drawer, added or not, its config checked as a save
                          would and a saved step's masked secrets restored first, `step_test_config`; or a saved step
                          as saved: the watch's own id, name, delivery and newest item through the step's map,
                          `fields` or `columns`, under a `<kind>:test-<n>` key, and the inputs from other steps it went
                          without, `missing`), resource_steps.py (a resource's Used by: ResourceUsedBy, and
                          ResourceDeleteOperation, refused while a step names it, or for the last one while steps
                          run on it as the default, judged on the row under its lock, through its kind's service
                          and `in_use_fix` in `_KIND_SPECS`; the owning app's views call it: webhooks,
                          integrations/openbower, integrations for an LLM or a Slack connection)
  registry.py             CONFIG registry: kind -> Pydantic config class, the built-ins from the schema's `ACTION_KINDS`
                          (parse / validate / merge / load_config; check_config_class on every register: a kind's outputs,
                          input map and kept settings fit, and output fields come from `OutputFieldsConfigBase`)
  policy.py               write-time guards (engine registered, digest interval bound, every `DestinationUrl` field's SSRF, an action's kind fixed,
                          a delivery's saved `fields` map, a webhook's `auth` / `webhook_id` and an OpenBower step's `signal_id` kept: outdated_client_refusal)
  run_messages.py         operator-facing WatchActionRun.error + backfill-job.error strings (sanitized; raw cause -> logs)
  delivery_key.py         a post's key in a delivery body (webhook item `key` / OpenBower row `external_id`), built with the senders' inputs; the attempt records it per post (`entry_keys`)
  delivered_item.py       what a delivery sent for one feed item, read back for the run detail: the optional hooks a delivery kind defines beside its body builder (`delivered_item`; OpenBower's reads its row with `SignalPush` (`integrations.openbower.services.signal_push`), which builds the envelope; `feed_item_entry` finds a feed item's entry; `check_delivered_item_hooks` refuses a plugin's that can't take the call), and the reads (`delivered_item_reader_for`, `delivered_item_values`)
  management/commands/    process_due_watches (trigger) / process_due_backfills (queue setup) / process_due_runs (drain) / process_due_digests (flush)
  api.py / views/ (watch.py a watch's own CRUD, actions.py one step: add at a rank, edit, remove, move, what its input map can name, step_test.py a step's Send test, audit.py runs + deliveries read views, run_detail.py one run, summary.py the watch summary and its range, account_activity.py Activity across the account's watches (list, summary and series), backfill.py backfill submit + status/list, bower.py connect-bower)
  serializers/ (watch.py a watch's shapes, steps.py one step's: watch_action_wire, its resource's name (resource_names_of), audit.py runs + deliveries, backfill.py backfill jobs) / urls/ (watch.py /v1/watches, action.py leaf /v1/actions/<id>, activity.py, account_activity.py /v1/activity, delivery.py, backfill.py: one module per mount in conf/urls.py) / constants.py
```

## File shape per app

```
<app>/
  services/<resource>.py    # CRUD + read services
  operations/<verb>.py      # one-shot `XOperation(...).run()`s (a check, a send); imported from
                            # their modules. integrations/<service>/ has the same shape per service
  models/<model>.py         # Django models (no admin)
  apps.py                   # may have ready() to load registries
  migrations/
  tests.py                  # split into tests_<topic>.py when it nears the 350-line cap
  testing.py                # optional: test helpers other apps' tests import (rows written as
                            # stored, bypassing the service, e.g. `webhooks.testing.stored_webhook`)
  views.py                  # only if the app exposes HTTP; a views/ package (one module per
                            # subject, imported from there) once it outgrows one file, as
                            # serializers/ and urls/ do (watches, feeds' views and urls)
```

Apps are created with `python manage.py startapp <name>` inside the container (`make local-manage CMD="startapp <name>"`), then customized per these conventions.

## Models & data access

- **Every model inherits `common.models.BaseModel`** -> ULID primary key + `created_at` + `updated_at`.
- **Order by the ULID PK, never `created_at`.** ULIDs are lexicographically sortable by creation time (the timestamp is the high bits), so `order_by("-id")` is newest-first using the indexed primary key. `created_at` is a redundant sort key with worse properties (timestamp ties, clock skew, an extra index). Use `id` for chronological ordering; `created_at`/`updated_at` are for display/audit, not sorting. The one exception: Activity's entered list and chart range, page and bucket by `created_at` (its chart groups by a time in the reader's zone, which an id can't), through `watchrun_acct_entered_idx`.
- **No `ForeignKey`. Char pointers only.** Cross-model references are `CharField(max_length=26)` named `<thing>_id`. Stale data is OK; no cascades; no auto-indexes. Add `db_index=True` only when a specific lookup needs it. Because there is no cascade, a service that deletes a parent owns the cleanup of its children (e.g. `WatchService.delete` removes the watch's feeds, paths, actions, runs, AND digest-window rows in one transaction).
- **No direct `Model.objects.*` outside the model's owning service module.** All access goes through `<app>/services/<resource>.py`. One deliberate exception: where work is picked up, the drain (`services/runs/_drain.py`: `_watches_with_work`, `_watch_on`, `count_due`) reads `Watch`, and the digest flush (`services/digest.py`: `_flushable`) reads `WatchAction`, `WatchPath` and `Watch`, inside their own statements, so a pause and a claim can't be decided from two different reads.
- **An account's secrets live in the vault** (`vault.Secret`, through `vault.SecretService`): a connection's API key, a saved webhook's target (its URL, header values and sign-in) and a saved OpenBower signal's webhook URL each sit in one `Secret`, sealed under the one key in `SECRETS_ENCRYPTION_KEY` (`vault.box.SecretBox`), and the row that holds it points at it by `secret_id` (a char pointer, as every reference here). A secret records what holds it (`owner_kind`, `owner_id`); a key change names one it can't open by it. The holder's service decides what the sealed string means (a connection: a JSON object of its secret fields; a webhook: its whole target; a saved signal: `{"webhook_url"}`, its masked copy derived on read from the row's clear `origin`, so it has no stored `shown` and needs no masking migration). **The vault is written as its own store, never in one transaction with the holder's row**, and every holder writes through the one copy of that protocol, `vault.SecretOwnerWrites` (a holder passes a `SecretOwner`: its manager, its kind, its errors): a create writes the secret, then inserts the row pointing at it (a refused insert discards the secret); an edit writes only what changed: only the secret (what reads mask) -> the row claimed first (its `updated_at`), then `SecretService.replace` in place; only the row -> the row; both -> a new secret, the row switched to it, then the old one discarded; a delete removes the row (with `if_unchanged`, only as it was read), then discards the secret on commit; a holder whose rule spans its rows (one default) passes `before`, row-only writes run in the row's own transaction (clearing another row's default). Every edit's row write is an `UPDATE` conditional on the row as the edit read it (its `secret_id` and `updated_at`): a row deleted meanwhile is the view's 404 (`ConnectionGone` / `WebhookGone` / `SignalGone`), one another edit wrote since is a 409 (`ConnectionChanged` / `WebhookChanged` / `SignalChanged`), never merged over it; never `save()` on an edit, never `_state` or other Django internals. A connection's address moving to another server always takes a new secret, even with the same key typed again. A failure can leave a secret nothing points at, never a row without its secret or with the wrong one: `clean_orphaned_secrets` (daily) deletes those over an hour old, asking each owner app which secret its rows point at now (`vault.owners`, registered from its `AppConfig.ready()`; a kind nobody registered is refused, not guessed). A dry run writes nothing to the vault. Only the holder's service opens a secret (`SecretService.open`, held to the account), at the moment it's used; a read for the wire never opens it (a connection's clear settings, a webhook's `shown`). `shown` is stored: a change to the masking (`redact_url`, `target_redacted`) ships with a data migration that refreshes every row's `shown` from the vault, its masking frozen in the migration as `webhooks 0002` does; `FrozenMaskingTests` fails when the app's masking stops matching `0002`'s. A step with its own target (a webhook's URL, headers and sign-in, an OpenBower step's URL) keeps those secrets in its config, as typed; one pointing at a saved webhook or signal keeps none. A send reads a saved one through its owner service's sendable-by-id reader, which reads the row again on a vault miss (`vault.services.read_owned_secret`: a delete or a URL swap between the row and the vault read is gone, or read with the new secret; only an unchanged row is the key). The key is required at boot (never derived from `SECRET_KEY`; anything but dev, `DJANGO_ENV=local`, refuses `.env.example`'s). A secret the key doesn't open (sealed under another) is asked for again ("reconnect", or the webhook entered again), never guessed. Changing the key re-encrypts the one `Secret` table a batch at a time (rows locked and committed per batch), whatever holds the rows; a run that stops partway is finished by running it again with the same new key (a row the new key already opens counts as done): `make rotate-secrets-key` self-hosted (the steps are `scripts/rotate-secrets-key.sh`'s), `manage.py rotate_secrets` elsewhere (`conf/settings/cloud.py`'s checklist).
- **Services are classes, not loose module functions.** One class per primary entity (e.g. `WatchService`, `WatchActionService`, `FeedService`). Instance methods for account-scoped operations; a nested `class Global:` (with `@staticmethod` methods) for cross-tenant operations.
- **Account-scoped services bind their scope in `__init__`** and raise `ValueError` if `account_id` is missing or empty. Methods then drop the `account_id=` kwarg; `self.account_id` is the single source of truth. Scoped services also assert that incoming domain objects match `self.account_id` (defense-in-depth at the seam; `ValueError` if a foreign-account object is handed in).
- **System-level operations live under `<Service>.Global`** as static methods. These are the only place cross-tenant queries happen; reach for them sparingly (schedulers, admin / debug entry points). The drain's `WatchActionRunService.Global.claim_due` and `WatchDigestWindowService.Global.iter_due` are the cross-tenant scans the crons drive.
- **Every user belongs to an account.** Signup binds one (`SignupOperation`), and `AuthUser.account_id` is non-null, so `/v1/auth/me` + login raise on an account-less user. `User.objects.create_superuser` therefore REQUIRES an `account_id` (raises `ValueError` without one, and checks the account exists) and binds the admin to it. `manage.py createsuperuser` passes none and will raise mid-prompt, so mint an admin from a shell instead: create or pick an Account, then `User.objects.create_superuser(email=..., password=..., account_id="<id>")`.
- **One-shot orchestrators are `Operation` classes**, not `Service` classes. Build with the domain object (or its ids, when the operation doesn't need the object: `ResourceDeleteOperation(account_id, resource)`), call `.run()` once, discard. Use this when an action has internal state across helpers (counters, watermarks) and would otherwise force every helper to thread the same args. Examples: `FeedPollOperation(feed).run()` (poll a feed's sources), `WatchTriggerOperation(watch).run()` (enqueue runs for new feed items), `WatchDrainOperation(run).run()` (execute one claimed run), `WatchDigestFlushOperation(window).run()` (emit one digest batch). The `Service` suffix stays reserved for reusable, account-scoped services; `Operation` signals "single-use, not reusable."
- **Operations instantiate scoped services internally** from the domain object's `account_id` (or the `account_id` they're given); callers just hand in a domain object or its ids. Service constructions belong on `@cached_property` so `__init__` stays validation-only. One exception: `ConnectionService` runs its kind's `ConnectionCheckOperation` on a write and in `reports.check_now` (Check now, the background pass, `engine_status`); a check operation opens no service.
- **Services and operations know nothing of HTTP.** No `rest_framework` import, no status codes, no 404s: they raise their own named errors (or `DoesNotExist`) carrying what went wrong, and the view maps each to a status and body (`<noun>_or_404` lives on the view mixin in `<app>/api.py`; `watches/views/bower.py` answers the bower connect's errors: `StepNotSaved` the coded 409, the rest a 400 keyed by the body's field when it's about one). Returning a schema model (`WebhookTestResponse`) is data, not HTTP, and is fine.
- **`get`/`get_by_<field>` raise `DoesNotExist`.** Never return `None`. Type stays `-> Model`; callers handle missing via `try/except`. If "might not exist" is the normal path, add a separate `find_by_<field>` returning `Model | None`.
- **Return iterators for collections.** Use `.iterator(chunk_size=N)`; callers `list(...)` if they need to materialize. Bulk writes use `.bulk_create()` / `.bulk_update()`.
- **Chunk `id__in` / bulk lists under the DB parameter ceiling.** Backends cap host parameters per statement (`common.db.ID_IN_CHUNK`); chunk with `itertools.batched(ids, ID_IN_CHUNK, strict=False)`. This bounds the per-statement width, not peak memory; bound memory separately (e.g. `DIGEST_MAX_BATCH_ITEMS` caps a digest batch before it's loaded).
- **Every query hits an index.** A service WHERE is covered two ways. **Fully** — every column is indexed via `db_index=True`, a `UniqueConstraint`, or `Meta.indexes`; don't add an explicit index when a `UniqueConstraint` already left-prefix-covers the read path. **Partially** — an indexed *prefix* carries the selectivity, narrowing the read to one bounded scope, and the remaining column(s) are filtered on that bounded result with no index of their own: the filter's cost scales with the *scope's* row count, not the table's (e.g. `kind` atop the `(account_id, feed_id)` prefix sifts a single feed's sources in `iter_by_kind` / `iter_for_poll(exclude_kinds=…)`, never the whole Source table). Partial coverage holds ONLY when the prefix is what makes the query selective — a trailing filter the prefix does NOT first narrow to a bounded scope is a table scan and needs its own index. Correlate cross-table subqueries on the full key so they ride an existing index (e.g. `_due`'s `~Exists` over the digest-window table correlates on `(account_id, action_id)`, the window's unique key). A partial index's condition must be exactly what its query filters on, or the planner won't use it: the drain's `watchrun_watch_due_idx` (queued runs by `(account_id, watch_id, scheduled_at)`, partial on pending and retrying runs) matches `_due`, held by a test; the `(state, scheduled_at)` index serves the reaper's scan of running runs.
- **A squashed migration keeps its `replaces` list** for as long as a database from before the squash may be restored (a backup, an import): `migrate` and `common.applied_migrations` read that database's older rows through it. Remove it, and delete the files it replaced, only when no such database can come back.

### Call-site shape

```python
# Account-scoped (the common case)
svc = WatchService(account_id=account_id)
watch = svc.get(id)
actions = svc.action_svc.list_for_path(watch.initial_path_id)

# Cross-tenant (rare; scheduler, admin)
for watch in WatchService.Global.iter_active():
    ...
for feed in FeedService.Global.iter_due_for_poll(now=now):
    ...
for run in WatchActionRunService.Global.claim_due(now=now):
    ...

# One-shot Operations (the crons)
WatchTriggerOperation(watch).run()                # enqueue runs for new items (computes now internally)
WatchDrainOperation(run, now=now).run()           # execute one claimed run
WatchDigestFlushOperation(window, now=now).run()  # emit one digest batch
```

## Scoping

- **Every domain model carries `account_id` + `user_id`.** `User` and `Account` themselves are exempt; they *are* those entities. **Auth credentials are also exempt from `account_id`**: `auth_api.CliToken` (the CLI personal access token) carries only `user_id`, because it authenticates a *user*, not an account, the active account is resolved per request from the user's primary account, exactly like the OAuth session token. Pinning an account into the credential would diverge from how sessions behave.
- **Every account-scoped service query filters by `self.account_id`.** Cross-tenant data leakage is impossible by construction. The only escape hatch is `<Service>.Global.*` for explicit system-level ops.
- **Unique constraints are `account_id`-first** (FeedItem's `(feed_id, source_kind, external_id)` is the one exception: an item belongs to its feed) so an account-scoped read rides the constraint's backing index as a left-prefix. As shipped: `(account_id, watch_id, feed_id)` on WatchFeed; `(account_id, path_id, rank)` on WatchAction; `(account_id, watch_id, feed_item_id, action_id)` on WatchActionRun; `(account_id, action_id)` on WatchActionDigestWindow; `(account_id, name)` on Webhook; `(account_id, kind, name)` and `(account_id, kind)` where `is_default` on Connection; `(account_id, name)` and `(account_id, external_id)` on OpenBowerSignal; `(account_id, feed_id, spec_hash)` on Source; `(account_id, feed_id)` on FeedCleanup.

## Types

- All service functions, manager methods, helpers: fully type-annotated.
- `django-stubs` is installed so ty resolves `.objects`, manager generics, and field descriptors. When something still trips ty, fix it properly: explicit `ClassVar[Manager[Self]]` annotation, `cast()` at the field boundary, or a small helper in `common/`. `# type: ignore` is a last resort with the specific rule name, used only when no principled fix exists.
- Generic helpers use PEP 695 type parameters (`def load_typed[T: WatchActionConfigBase](...)`), not `TypeVar`.
- Run `make local-types` before declaring done. Don't reach for `# type: ignore`, `# noqa`, or workarounds to make checks pass; find the root cause.

## Naming in code

- **A part of a parent is named from its parent.** When a value lives inside another record, its variable, function, field, module and wire names say which parent it belongs to, so the hierarchy reads from the name alone: one feed item's entry in a delivery's body is a `delivered_item` (`delivered_item_values`, `RunDelivery.item`, `watches/delivered_item.py`), not `sent`; the lookup that finds it in the body is `feed_item_entry`. A bare verb or adjective (`sent`, `entry`, `reader`) doesn't say what it is part of.
- **Code says the code's nouns, not the UI's.** A feed item is `feed_item` / `item` in names and docstrings, not "post"; a Slack user is `user` in code and on the wire (`SlackUser`, `/slack-users`, a recipient's `kind: user`), not "person"; UI copy and CLI words keep their own ("Filtered out" for a run the code calls `gated`, "Person" and `magpie connection slack people` for a Slack user).
- **`request` is only ever the HTTP request.** Views and helpers that read one call it `request`; a service or operation never names anything else that, so a request's body handed in is a `spec` (`BowerConnectService.connect(watch, spec)`, `set_config(action, spec=...)`) or its model's own noun, and no name shadows the method it's passed to.

## Typed-blob pattern (Feed, WatchAction, WatchActionRun)

**A built-in step kind is one entry in the schema's `ACTION_KINDS`** (`openmagpie_schema/watch/_kinds.py`: its config and result, its input / wire / run members, its `role`, whether it's `testable`). Core's config registry, the contract's models and `x-action-kinds`, the CLI's export columns and the web's `STEP_KINDS` read it; guards hold the three unions to it at import, and `tests_action_roles` holds the executors' roles and Send a test to it. A new kind adds: its `WatchActionKind` value, its config and result in `watch_actions/`, its three members and their place in each union, its entry, its action in `watches/actions/` (and `run_messages` words), and the web's read view (`STEP_VIEWS`), words (`STEP_WORDS`) and form (`STEP_EDITORS`). An address a kind sends to is typed `DestinationUrl` (`openmagpie_schema.urls`), so every save checks it; a kind whose runs produce output fields for later steps is built on `OutputFieldsConfigBase`; a built-in's executor takes its role from the entry.

Each model carries queryable common fields top-level + a `data`/`config`/`result` `JSONField` whose schema is owned by a Pydantic class (registered per `kind`). The shared classes live in `packages/openmagpie-schema` so the server and CLI validate against one definition.

**Convention for those Pydantic classes: a mutable field default is `Field(default_factory=...)`, never a bare `[]` / `{}` / `Model()`.** Pydantic v2 deep-copies bare defaults so they are not a shared-mutable-state bug, but the package is uniform on `default_factory` (see `watch.py`, `feed.py`); keep new fields consistent. Immutable defaults (`0`, `""`, `None`, a `Literal`) stay inline.

- **`Feed.data`** is validated by a Pydantic config keyed off `Feed.kind` (see `feeds.registry`). v1 kind is `"curated"` -> `CuratedFeedConfig` (retention + default_field_map). The actual source set lives on `feeds.Source` rows; each row owns its own watermark. The Feed owns the poll loop.
- **`WatchAction.config`** is the PURE kind-specific blob; the discriminator `kind` is a sibling column, NOT nested in the blob (k8s-style adjacent tag). Validated by `watches.registry` (kind -> config class): `semantic_filter` -> `SemanticFilterConfig`, `extract` -> `ExtractConfig`, `webhook` -> `WebhookConfig`, `bower` -> `BowerConfig`, `slack` -> `SlackConfig`, `log` -> `LogConfig`. Per-kind classes carry a `CONFIG_KIND` ClassVar and no `kind` field. Validation is a registry dict, NOT a Pydantic discriminated union.
- **`WatchActionRun.result`** is the kind-specific result blob (validated per kind), stored for the run audit: `SemanticFilterResult {passed, score, reason, enrichment_status, threshold, model}` (the bar the run was judged by, and the model), `ExtractResult {extracted, status, enrichment_status, model}` (`extracted` holds every declared field, "" for an unfilled one), `WebhookResult {http_status, missing}`, `BowerResult {http_status, accepted, error, detail, missing}`, `SlackResult {http_status, error, missing}` (Slack's code when it refused), `LogResult {rendered, missing}` (`missing`: the inputs from other steps the run's own item took as None, and why; recorded per run by the drain and the digest flush, never the batch's).
- **`FeedItem.data`** is the full `SourcePayload.model_dump()` of a polled item (the browsable log; all items). `FeedItem.source_kind` / `source_label` / `source_meta` denormalize the producing Source row for cheap read paths. Actions read live `FeedItem.data` at run time (the run row stores no item snapshot).
- **Secret-bearing configs** (webhook url + header values + `auth`'s secret, its token, password or key, sent as the header `WebhookTarget.sent_headers` builds, a step's own target through `WebhookConfig.own_target`; bower url) implement `redacted_dump()` (mask on read) and `merge_preserving()` (restore an unchanged masked secret from the prior row on edit). A webhook's `auth` kinds (`WebhookAuthKind`) are a closed union: a CLI that doesn't know a new kind reads that step as one it can't read (the tolerant reader: "newer than this version", every edit of it refused), so the CLI that knows it ships before the server that writes it (a new field on a kind is ignored by older CLIs). The server never returns a real secret; an edit that submits a still-masked secret with no prior to restore from (a new action) is rejected.

## Watch execution model: trigger -> drain -> flush

A `WatchActionRun` is ONE action against ONE FeedItem. Four cron stages, each a `SingleFlightCommand` (a pass that outruns its interval self-skips instead of stacking), each backed by `common.locks.job_lock`. Stage 1b (backfill) is on-demand (only does work when backfill jobs are queued):

```
# stage 1 — TRIGGER (process_due_watches): enqueue head-action runs for new items
for watch in WatchService.Global.iter_active():
    head = initial_actions(watch)[0]            # first action by rank order, NOT a rank==0 lookup
    for feed in subscribed feeds:
        scan FeedItem.id > WatchFeed.last_item_id
        if head is a digest: open its window first, stamp scheduled_at = window close
        enqueue a PENDING run for `head` per item   # idempotent on (account, watch, feed_item, action)
        advance WatchFeed.last_item_id

# stage 1b — BACKFILL (process_due_backfills): on-demand re-enqueue over history
reap_stale()                                   # RUNNING past WATCH_BACKFILL_STALE_SECONDS -> FAILED (retryable/terminal by completed_at)
for job in claim_due():                         # CAS PENDING/retryable-FAILED -> RUNNING, attempts += 1
    WatchBackfillOperation(job).run()           # resolve source; if replace, delete terminal runs of target + downstream; enqueue PENDING target runs
# the DRAIN below then executes those runs. Ordered before DRAIN only where the tick
# is serial (local-tick / tick.sh); under independent tickers they drain next pass.

# stage 2 — DRAIN (process_due_runs): execute due per-item runs
reap_stale()                                   # RUNNING past WATCH_RUN_STALE_SECONDS -> FAILED (crashed worker)
for run in claim_due():                         # watch by watch: active watches with the oldest work, up to `_PER_WATCH` runs each, oldest first;
                                                #   CAS PENDING/FAILED -> RUNNING, attempts += 1, watch still on; excludes digest actions
    outcome = registry.get(action.kind).run(action, items=[item], context=ctx)  # uniform batch call (one item)
    complete(run, outcome)                      # guarded CAS write
    if outcome.state == SUCCEEDED: enqueue_next(run, action)   # advance to next rank (instant: now; digest: window close)

# stage 3 — FLUSH (process_due_digests): emit accumulated digest windows
for window in WatchDigestWindowService.Global.iter_due():
    WatchDigestFlushOperation(window).run()     # gather the action's pending runs (capped), run_batch, complete, advance, close-if-drained
```

- **Turning something on starts from now.** A new subscription (watch create, or a feed added in an edit) and a watch resume put `WatchFeed.last_item_id` at the feed's newest item (`watches/services/watches/_cursors.py`); a feed resume moves its sources' watermarks to now (`SourceService.start_from_now`; a resume with `resync_from`, the feed's PATCH, then moves them to that time in the same transaction, `feeds/operations/change.py`), so a new source's chosen start (`last_event_at`) is refused on a paused feed, and once a feed has polled it can't reach further back than the feed keeps items (`SourceSetMixin.check_starts`). Older items reach a watch only on purpose: a backfill for items the feed already has (a start's `occurred_since` queues one over its first step), or a source rewind (`sources/seek`) for posts the feed never collected (items are deduplicated, so a rewind doesn't re-deliver what's stored; every watch on the feed sees what it adds). A cursor is blank only when its feed had no items yet.
- **"Due" = pending (or a failure still due a retry), not finished, under the attempts cap, `scheduled_at <= now`, not a digest step's, and its watch on** (`_due` + `_watch_on` in `services/runs/_drain.py`, served by `watchrun_watch_due_idx`). The drain asks for the active watches whose oldest due run is oldest (one index probe per active watch), claims up to `_PER_WATCH` of each one's due runs oldest first, and asks again; a round that claims nothing ends the pass. So a paused watch's queue is never read and a big backlog takes a share per round instead of the whole pass. A pass works only on what was due when it started (its `now`): work that falls due during it waits for the next pass. A transient failure (or a stalled run the reaper resets) is due again only after its backoff, `WATCH_RUN_RETRY_BACKOFF_SECONDS` times the attempts it has used, counted from when it failed (`retry_at`; a digest batch instead retries on the next flush): its new `scheduled_at`, so a pass doesn't retry it straight away and a down destination isn't hammered. Instant delivery stamps `scheduled_at = now`; a digest successor is stamped the window close. Flushing is clock-driven, never an item arrival.
- **The row IS the lock at both ends.** `claim_due` and `complete` are compare-and-swap UPDATEs keyed on `(state, attempts)`: overlapping drains can't double-execute, and a drain whose claim was reaped + re-taken mid-run can't double-complete (its stale write matches no row, returns None, never advances the chain). `attempts < WATCH_RUN_MAX_ATTEMPTS` bounds retries; the reaper recovers crashed RUNNING rows.
- **Don't assume a run's watch exists.** A drain completion committing during `WatchService.delete` can queue the post's next run after the delete's snapshot, leaving a `pending` run with no watch that the drain never claims. Code reading runs must tolerate it; clearing such rows is a sweep of runs whose watch is gone.
- **A paused watch runs nothing.** `Watch.is_active` is the one truth, read where work is picked up: the drain only asks active watches for work and re-checks the watch in each claim (so a pause landing mid-pass stops the rest), and the digest flush only visits due windows whose watch is on (`iter_due`), checking again right before it starts each one (`is_flushable`), since its due list is read once per pass. A window already sending finishes, all its slices: it's one delivery in flight, like a run already running. Runs keep their state while paused and nothing is written to them on pause or resume; a run already running finishes, and its next step's run waits. A paused watch's digest window stays open and due, and goes out as one batch after resume.
- **Failure taxonomy.** `SUCCEEDED` -> advance the chain. `GATED` -> ran cleanly but halts the chain (a semantic filter scoring below threshold; not a failure). `ERRORED` -> permanent defect the impl detected (deleted action / pruned item / unknown kind / blocked webhook / 3xx-4xx) -> no retry. `FAILED` -> transient (5xx / timeout); retried while under the attempts cap, then terminal. `SKIPPED` -> deliberate non-run. Impls return SUCCEEDED / GATED / ERRORED; they raise only on UNEXPECTED failure, which the drain maps to retryable FAILED. `run.error` is a sanitized `run_messages` string; the raw cause goes to the logs keyed by run id.
- **The expensive leg runs OUTSIDE any transaction** (the LLM judge, the webhook POST). Only the terminal write + the next-action enqueue share one short atomic block, so a SUCCEEDED run and its successor commit together without holding a lock across the network call.

## Action chain rules

- **Actions belong to a `WatchPath`, ordered by a dense integer `rank`** (0..N-1 today, unique `(account_id, path_id, rank)`). Resolve chain position by ORDER, never by a literal rank value: the chain entry is the lowest-rank action (`list_for_path(...)[0]`, rank-ordered), and "next" is the smallest rank strictly greater (`next_in_chain`) — both gap-safe so a future sparse-rank optimization can't break them. Don't write `WHERE rank == 0` / `rank + 1`. v1 creates exactly one path per watch; `Watch.initial_path_id` points at it. A watch subscribes to a SET of feeds (`WatchFeed` rows, each with its own `last_item_id` watermark).
- **A path holds at most `PATH_MAX_ACTIONS` (128) steps.** Checked in the create / update serializer (before anything is written, a dry run included) and in `add` inside the lock; `replace_chain_locked` checks too. `ChainFullError` is a `PolicyError`, so every caller that refuses one with a 400 refuses it.
- **Every chain change takes `path_chain_lock(path_id)`**: `add`, `remove`, `move` and `replace_chain` (they renumber ranks), and `set_config` (its input-map check, `check_edit`, judges the chain's order, so a move can't slip between its check and its write). HARD RULE: acquire the lock OUTSIDE the transaction (`with lock: with atomic:`); a lock released before commit corrupts. A whole-watch edit is one scope: `WatchService.update` takes the path's chain lock, then one transaction for the scalars, the feeds and the chain (`replace_chain_locked`, `replace_chain`'s body without its own lock and transaction), so a chain refused or contended leaves the watch as it was. It renews the lease before writing the chain (its feed and watch row locks can wait on other transactions) and refuses with the same 409 if it lapsed. `create` writes its chain in its own transaction with no lock: its path is new and no other transaction can see it before the commit, and a chain refused at its write (an `id` on a new step) takes the watch with it rather than leaving one behind. Loser of the lock -> `ConcurrentChainError` -> 409.
- **`replace_chain` is an upsert by action id** (Terraform `for_each`, not `count`): a spec with a known `id` updates that row in place (id + run history + secret survive), no id mints a new action, an absent row is deleted, ranks renumber densely. This is what makes a reorder safe and keeps the secret with its own endpoint.
- **An action's kind is fixed once it exists**, like a feed's: an edit that changes it is a 409 `{"error": "kind_immutable", "detail": ...}`, refused in the view before anything is validated or written (`watches.api.refuse_kind_change` for a watch PUT, its dry run included; `kind_change_refusal` in the action PUT), with `watches.policy.enforce_kind_unchanged` in `replace_chain` / `set_config` as the backstop. Doing something else is a new action (add it, delete the old one), so an action's run history, and every count built from it, is of one kind (runs from before this rule may still mix kinds).
- **A save can't leave out a delivery's saved `fields` map, a webhook's saved `auth` or `webhook_id`, an OpenBower step's `signal_id`, or an LLM step's `connection_id`** (a kind's `KEPT_WHEN_SAVED`, each key with what a current client sends to do without it, said in the refusal: `fields: {}`, `auth: null`, `webhook_id: null` / `signal_id: null` with a `url`, `connection_id: null` for the default LLM): only a client older than the setting does, and it would drop what it can't see. It's a 400 `{"error": "client_outdated", "detail": ...}` naming the step and the key, refused in the view before anything is validated or written (`watches.api.refuse_outdated_client` for a watch PUT, its dry run included; `refuse_dropped_setting` in the action PUT), from the predicate `watches.policy.outdated_client_refusal`. The `fields` map is kept only for the kinds that send item fields (`DeliveryItemFields`: Webhook, Log): a kind whose map is required (OpenBower's `columns`) always sends it, so leaving it out is that field's own "required". A key in `KEPT_WHEN_SAVED` that isn't one of the kind's fields fails its registration (`check_config_class`).
- **A digest delivery is allowed at ANY position, including the chain head.** Whoever enqueues the digest action's runs opens its window first (so `claim_due` excludes them and they batch instead of delivering instant): for a head digest that's the **trigger** (it has no preceding action to open the window on advance, so it opens it once per cycle before the head runs land); for a non-head digest that's the **advance** (`enqueue_next` opens the window when the preceding action succeeds). There is no positional guard. All three paths that queue runs (the trigger, the advance, a backfill) ask one helper, `operations/schedule.py` `run_due_at(action, now=...)`, which opens a digest step's window and returns its close (or `now` for an instant step); a new way of queuing runs asks it too.
- **Every queued run names its prior run, blank only where its item enters the watch.** The advance passes the run that finished; the trigger and a backfill go through `enqueue_many`, whose `_priors` gives each new run the source step's run (a later step's backfill) or the item's existing entry in the watch, leaving it blank only for an item with no entry. A blank prior run is Activity's "entered", so a new way of queuing runs goes through `enqueue_many` or names its prior run too.
- **Moving an action off digest (or removing it) drops its `WatchActionDigestWindow` row.** `claim_due` excludes a run while its action has a window row, so a lingering window strands the now-instant runs PENDING forever. An edit INTO digest leaves window opening to the trigger/advance on the next item; `set_config` only deletes a window (on a digest->instant edit), never creates one.

## Delivery: instant vs digest

- **`delivery` is a config field on the delivery kinds** (webhook, bower, slack, log), shared via `DeliveryConfigBase` (`delivery: instant|digest` + `digest_interval_seconds`). `semantic_filter` is a filter, not a delivery, so it doesn't carry these. The presence rule (DIGEST requires a positive interval) is a pure invariant in the shared schema; the magnitude bound (min/max seconds) is settings-coupled and lives in `policy`.
- **A digest is the ACTION's property, not the run's** — there is no per-run digest flag. A run is "digest" iff its action has a `WatchActionDigestWindow` row. The window is a FIXED window anchored at first arrival (`close_at = now + interval`; later arrivals join without extending it). Window open/close is coordinated by `select_for_update` on the window row INSIDE the caller's transaction (a cache lock can't live in the drain's completion txn).
- **The flush gathers the action's pending runs as the batch** (capped at `DIGEST_MAX_BATCH_ITEMS`, or the kind's `max_batch_items` / `max_batch_bytes` when smaller, read with `batch_limit`; a larger window drains in slices within the same flush), emits once per slice via the impl's `run` (webhook: one POST with per-item `key`s for receiver dedup; bower: one push of rows keyed by `external_id`; slack: one message of cards, its summary saying "N of TOTAL" for a slice; log: one entry), marks them succeeded + advances each, then closes the window iff drained (re-checked under the row lock so a straggler during emit isn't orphaned). A transient batch failure burns one attempt per run (the digest analog of the claim-time cap) so a down destination drains to terminal instead of re-emitting forever.
- **Digest delivery is at-least-once by design**: the emit is OUTSIDE the terminal transaction, so a crash after a successful emit but before the commit re-emits next flush. Webhook carries a per-item idempotency `key` and bower a per-row `external_id` (plus a `request_id` per push); a duplicate log line is harmless; Slack has no key to dedup on, so a re-emitted Slack digest posts a second message. Receivers MUST dedup on those keys.

## Plugins (connectors, engines, actions)

Same shape inside each owning app:
```
app/
  <thing>s/
    protocol.py / base.py   # Protocol + shared DTOs
    <impl>.py               # concrete plugins
  registry.py               # name -> instance
```

- Adding a new plugin = one file + one registry entry.
- Connector classes declare both `kind: str` and `payloads: list[type[SourcePayload]]`; the `register(...)` call references the class attrs (no string duplication).
- A connector that can't poll without a server setting (an API token) declares `required_settings: ClassVar[dict[str, str]]` (setting name -> where its value comes from). Feed writes and the poll then refuse its sources while the setting is empty, with guidance from `sources/required_settings.py`; don't hand-roll a token check in the connector or client. Setup one setting can't express (X's sign-in cookies, which can come from several places) goes in an optional `setup_problem() -> str | None` on the connector: what's missing, or None when ready. It must be fast and local (settings and local files, never a network call): every drawer open, feed write and poll pass asks it, with no timeout. `sources.required_settings.setup_problem` combines both and is the one readiness answer feed writes, the poll and `GET /v1/source-kinds` share; a hook that raises reads as not ready.
- **A payload's `external_id` is unique across its whole kind**, since a post's delivery key is `<kind>:<external_id>` and receivers dedup on it. A platform's id already is (a Reddit post id); a kind whose ids come from each publisher namespaces them at ingest by its source (RSS: `<feed key>:<guid>`, the feed key a hash of the normalized feed URL, `sources/connectors/rss/identity.py`).
- App `ready()` hooks import the registry so plugins self-register at Django startup, not lazily.
- **Action kinds have TWO registries, kept separate**: the CONFIG registry (`watches.registry`, kind -> Pydantic config class, validation) and the EXECUTION registry (`watches.actions.registry`, kind -> runnable `Action` impl). An action impl declares `kind` and implements `run(action, *, items, context)` (a uniform batch call: the instant drain passes a one-item list, the digest flush the whole slice), and, for a plugin kind, optionally a `role` (an `ActionRole`, from `openmagpie_schema.watch_enums`; a built-in's is its `ACTION_KINDS` entry's) and the batch limits, as `watches/actions/protocol.py` describes, which `register` checks.

### The `plugins/` app (fork / third-party extensibility)

Separate from the per-app registries above, the `plugins/` app is the seam for
extending OpenMagpie **without editing core**, so a fork stays cleanly mergeable
with upstream. **Read `plugins/README.md` before adding to it.** In short:

- `Registry[T]` (`plugins/registry.py`) is the generic `kind -> value` primitive
  for NEW categories. The existing config / action / source registries gained plugin
  `register*` entry points (a fork registers a kind end-to-end there; they reject a
  built-in, over-long, or duplicate kind).
- `plugins.loader.load_hooks` runs at startup (from `PluginsConfig.ready()`) and
  discovers self-registering hooks from `OPENMAGPIE_PLUGIN_HOOKS`
  (`module:function` paths) and `openmagpie.plugins` entry points (gated by
  `OPENMAGPIE_PLUGIN_ALLOW`). A bad plugin is logged and skipped, never fatal.
- Model-bearing plugins add apps via `OPENMAGPIE_EXTRA_APPS` and get their own
  database via `OPENMAGPIE_DB_CONFIG` (JSON), with `plugins.db.routers.PluginAppRouter`
  routing those apps off `default`. Misconfig fails loud (`plugins.guards` /
  `plugins.db.config`).

## Integrations: one authority per outside service

`integrations/<service>/` is the only code that knows a service OpenMagpie
works with (OpenBower, Slack, and OpenAI-compatible LLM servers in `openai_compat/`), laid out like an app (`services/`,
`operations/`, `exceptions.py`); what the account stores for it (its
`Connection`, and what it saves there, an `OpenBowerSignal`) is the `integrations` app's
models. It talks to the service's API, knows its
request and answer shapes and what each status means, checks whether an
interaction with it is valid, and translates in both directions: our
abstractions into the service's terms (a watch's item fields into its
column types, items into its push envelope) and its answers and errors into
ours (a refused saved key into `ConnectionNeeded`, an outage into one named
error). `watches` and the rest call it through those
normalized shapes and never handle a service's routes, payloads, statuses
or errors themselves. A step kind (`watches/actions/<kind>.py`) stays in
watches as the step; what it sends and how the service's answer reads come
from the integration. The one exception is the wire: shapes our clients read
or send (a step's config, its run result, the push as a delivery records it,
the connect's input and answer) are `openmagpie_schema`'s, as every contract
is. Facts about the service that no client reads (its limits, what its
statuses mean) are the integration's.

**A connection kind is its entry in the schema's `CONNECTION_KINDS`**
(`openmagpie_schema/connection_kinds.py`: its label, settings, cardinality,
report, the resource kind a step names it as, the outbound rules its address
follows, the class its check answers), its settings model and its
integration. A new kind adds its `ConnectionKind` value, its settings (in
`CONTRACT_MODELS`, `tools/schema_sync/models.py`), its entry (with its own
`check_result` in `connection_checks` when its check says more than every
kind's does), and its check in the integration: a `ConnectionCheckBase`
(`integrations/checks.py`) built from its settings alone, naming its
settings model (`SETTINGS`), one per API, each one line in `_CHECKS`
(`integrations/operations/check.py`, held to every model the entries name
by `tests_kinds`). A check's `_check` is the service's verdict and what it
learned; after a failed check of unsaved settings, the check endpoint asks
its `suggest_fix` for a fix to offer (an LLM's: the nearby address that
answers). A kind whose check reaches one of several accounts names what one
is called (`account_noun`), and an edit is held to the account it already
is by the connection service (`held_to_its_account`), for every such kind. When a step uses it, the
kind also adds its `ActionResourceKind` value (its `ResourceInUseCode` too,
held to it at import), names it in its entry (`step_resource`), and adds its
`_KIND_SPECS` entry (`_connection_spec(kind, ...)`, with its words, keyed by
that `step_resource`). A kind whose service has several accounts answers its
own class, naming the one reached (Slack's `SlackCheckResponse`: `workspace`,
read by shared code through `service_name()` / `service_id()`, as its report
is); a delete refused while
steps use the connection is the one `ResourceInUseResponse`, coded
`in_use_code(step_resource)`. The web reads each kind's label, cardinality,
account noun (its list's account column), check answer and step resource from
the contract's `x-connection-kinds` (`CONNECTION_KIND_FACTS`,
`tools/schema_sync/generate.py`); a kind an account keeps several of and a
step names also gets its web entries ([web/AGENTS.md](../../web/AGENTS.md)).

## HTTP API

- `djangorestframework` is in. All endpoints are DRF `APIView` CBVs (CBV + serializer for input + serializer for output).
- Keep `API_VERSION_PREFIX` in `core/conf/settings/base.py` in lockstep with `NEXT_PUBLIC_API_VERSION` in the web app.
- **Every `/v1/` route is trailing-slash-optional.** Use the two helpers in `common/urls.py` instead of `path(..., include(...))` / `path(..., view)`:
  - **`api_include(prefix, module)`** for every mount of an app's urlconf into a parent.
  - **`api_path(route, view, name=...)`** for every leaf route inside a urlconf.
  Django's `APPEND_SLASH` only fixes GETs (POST/PUT don't follow the 301), so matching both forms in URL resolution is the proper fix.

### Discriminated-config endpoints

For resources whose schema varies by `kind` (a `WatchAction` with `kind=semantic_filter|extract|webhook|bower|slack|log`), the write accepts an envelope `{kind, config}` with `kind` a sibling of the config blob. Validate `config` via the Pydantic registry that owns the typed-blob schema (`watches.registry.merge_config(kind, data, prior)` for anything that writes a step, `prior` None for a new one, which also refuses a masked secret there; `validate_config(kind, data)` for a read-only check such as a preview); don't duplicate the schema in a DRF serializer. Translate Pydantic `ValidationError` into DRF's nested 400 shape so a deep failure surfaces at the right path; a bad kind keys at `actions.N.kind` (a kind *change* to an existing action is the 409 `kind_immutable` instead, see the watches rules). Example: `watches/serializers/watch.py`.

A `Connection` is kind-keyed too, more simply: its body is `{kind, settings}`, `settings` validated against the kind's model (`openmagpie_schema.connection_kinds.settings_class(kind, settings)`: the kind's own, or the one for the API its settings name, `api`) in `ConnectionService.resolve`, with no registry merge; a refusal is a 400 under the setting's own name (`api_key`, not `settings.api_key`), as a check and the 409 name it.

### Normalized list responses (keyed side tables, not per-row embeds)

When list rows reference a related entity, **don't embed that entity on every row.** Put the rows' foreign keys on the rows and return the referenced entities once in a keyed side table on the envelope (`{id -> wire}`); the client joins by id in memory. Use one map per related type, and keep the side-table value models lean (display fields only). A referenced id with no entry (pruned / cross-account) is absent from its map; the row still renders by its id. Batch-resolve each map with a service `get_many` (no N+1). Don't reach into opaque JSON blobs (`result`, `FeedItem.data`) to build query filters; project display fields out of them in the serializer instead. Example: `ActionRunsView` returns `items` (run rows carrying `feed_item_id`) plus `feed_items {feed_item_id -> ...}` and `feeds {feed_id -> ...}`.

### Route naming

- A first-class entity (a hub other resources are addressed relative to) is a bare collection: `/v1/feeds`, `/v1/watches`, `/v1/actions`. Address one by its own globally-unique ULID at the flat collection (`/v1/actions/<id>`), even when it is created under a parent (`POST /v1/watches/<id>/actions`).
- A dependent record/component (no value apart from its parent) is parent-qualified, kebab-case, for its by-own-id detail route: `/v1/feed-items/<id>`, `/v1/feed-sources/<id>`, `/v1/action-activity/<id>`, `/v1/action-deliveries/<id>`.
- A child LIST stays nested under the parent; the sub-collection segment is bare, since the parent id is already in the path: `/v1/feeds/<id>/items`, `/v1/actions/<id>/activity`.
- A read across a whole account that no one parent owns is a bare collection named for what it reads: `/v1/activity` (the account's runs across its watches, with `/summary`); one record of it stays at its parent-qualified detail route (`/v1/action-activity/<id>`).
- A list ordered by id pages with the last row's id as its cursor, read through `common.api_params.parse_after` (anything that isn't an id is a 400 under `after`, never a query).
- A list ordered by a time pages with an opaque `(time, id)` keyset cursor (`common/keyset.py`: `encode_cursor` / `decode_cursor`; anything a list didn't issue, a bare id included, is a 400 `invalid_cursor`), backed by a plain index on `(account_id, parent_id, -time, -id)` over a NOT NULL time column (a feed's items: `occurred_at`). A list over several slices of one index (each `(state, kind)` of the account's runs, `/v1/activity`) reads each slice newest first to the page and merges them in one query (`UNION ALL`), the cursor applied in each slice. A list a client must read whole (the source set behind export / set) pages only when asked (`?limit=`).
- Multi-word path segments are kebab-case (`feed-items`, never `feed_items` or `feeditems`).
- What an account saves for an outside service groups under the service: `/v1/<service>/<resources>` (`/v1/openbower/signals`), its one by own id at `/<id>`, as `integrations/<service>/` holds its code. The service's connection stays `/v1/connections` (kind-generic, one row per service).

### URL surface

```
/v1/auth/...                                       (see Auth section)

/v1/feeds                                          GET/POST   feeds in account (POST: a refused source or start is 400 keyed `sources`; rows carry source_count and watch_count; `?q=` narrows to names containing it, any case, at most 255 characters like a name)
/v1/feeds/<id>                                     GET/PUT/PATCH/DELETE   (?sources=none: source_count without the rows; PUT with `?replace_sources=true` also replaces the source set with the body's `sources` in the same transaction, 400 keyed `sources` if one is refused, a new source's start included; without the flag PUT ignores `sources`; every answer carries `watch_count`; PATCH {is_active, resync_from?} (`FeedChangeInput`) pauses or resumes, and a resume with `resync_from` also moves every source to that time in the same transaction, and on a running feed it only moves them (`feeds/operations/change.py`), answering `FeedChangeResponse` (the view and `resynced_to`); 400 keyed `resync_from` if the time is refused, at `detail` for a kind with no sources or a `dry_run`; DELETE is 409 feed_in_use while a watch subscribes, with `watch_count` and the newest few watches named (the Watches tab lists them all); otherwise removes the feed and its sources and queues its items for `clean_deleted_feeds`)
/v1/feeds/<id>/sources                             GET/PUT/DELETE  source set: list (configured order; pages only with ?limit= / ?after=), replace (PUT; a refused source or start is 400 keyed `sources`), remove some or all (DELETE {ids} or {all: true}, never neither)
/v1/feeds/<id>/sources/seek                        POST       resync the feed's sources from a time: all, or only `ids`, in one transaction (body {to, dry_run?, ids?}; a paused feed is the coded 409 `feed_paused` with its `feed_id`: it resumes and resyncs through the feed's PATCH)
/v1/feeds/<id>/items                               GET        item log, newest published first (cursor)
/v1/feeds/<id>/watches                             GET        the watches that read the feed, newest first (cursor; the watch list's shape)
/v1/feed-sources/check                             POST       check a batch of sources before saving (per-row verdicts: new / duplicate / invalid)
/v1/feed-sources/<id>                              GET/DELETE one source by own id
/v1/feed-sources/<id>/seek                         POST       move one source's watermark (body {to, dry_run?}; a paused feed is the same coded 409: resume it, then seek)
/v1/feed-items/<id>                                GET        one item by own id

/v1/watches                                        GET/POST   watches in account
/v1/watches/<id>                                   GET/PUT/PATCH/DELETE   (PATCH changes any of `is_active`, `name`, `feed_ids` and never the chain: pause / start sends `is_active` alone; a start's `occurred_since` (`90m`, `2h`, `1d`, up to `WATCH_OCCURRED_SINCE_MAX_HOURS`) also queues one backfill of the first step over its feeds' items from then up to the start, its id the answer's `backfill_id` (null otherwise); a bad `occurred_since`, or one without `is_active: true`, is a 400 under it, a running watch a 409 at `detail`, one with no steps or a `dry_run` a 400 at `detail`; every answer, real or preview, carries `feeds`: name, is_active, source_count)
/v1/watches/<id>/actions                           GET/POST   the chain in rank order / add an action (rank insert or append; a chain already at `PATH_MAX_ACTIONS` is a 400 `{"error": "chain_full", "detail"}`, and create / PUT refuse more under `actions` in the same words); a delivery step sends to its own `url` or a resource: a webhook step to a saved webhook (`webhook_id`), an OpenBower step to a saved signal (`signal_id`), a Slack step to a Slack connection (`connection_id`, and its `recipient`: a channel or a user); one not the account's is refused under `config.webhook_id` / `config.signal_id`, and by a whole-watch create / PUT under `actions.N.config.<field>`, before anything is written; recorded as `WatchAction.resource` (`resource_kind` + `resource_id`), read at send time by the action (`HttpDeliveryAction.target`), and a read names it (`resource_name`)
/v1/watches/<id>/actions/test                      POST       Send test from a step with a receiver (webhook, OpenBower, Slack), added or not; a step with none (a filter, an extract, a log) is a 400 `step_not_testable`, as the action registry says (`delivery_action_for`) (`StepTestInput`: `{kind, config, id?}`; `id`, one of this watch's steps of that kind, keeps its masked secrets, else a 400 under `id`): what it would send (the watch's newest item through its `fields` or `columns`, a sample when it has none, under a key new on each send, so an OpenBower test adds a row each time; a digest's window) to where it sends, marked `X-OpenMagpie-Test`, not recorded; throttled with `/v1/webhooks/test`; 200 `StepTestResponse` (`ok`, the status, `error` in the step's words, `accepted` rows, OpenBower's own `detail` (none for rows that don't fit its columns, which the run keeps as their code alone), the `missing` inputs from other steps, which a test sends empty; a failure a run would retry by its status alone); the body is read only for OpenBower and Slack, bounded
/v1/watches/<id>/fields                            GET        (`/inputs`, its older path, still answers) what a step of `?kind=` added to the watch could take, before it exists (a form adding one lists its choices here): the same answer as `/v1/actions/<id>/fields` (for `bower`, each item field's and output's `column_type`, as a new signal's column for it); `?rank=` where it would go, listing only the steps before it (last when left out); 400 for a kind missing or not known, or a rank that isn't a whole number
/v1/watches/<id>/summary                           GET        every step's runs by state: finished in `?window=` (a preset, default 7d) or `?completed_since=` / `?completed_until=` (when runs finished: relative or ISO, at most 365 days back, not in the future; a lone end reaches back 7 days; window null), and the queue (no completed_at), with the range they cover
/v1/watches/<id>/connect-bower                     POST       send a bower step to an OpenBower signal saved in Settings | OpenBower (`name` its name, as the signals create and import take it, default the watch's, numbered when taken; a dry run refuses what the connect would, the signal's own checks included): an existing one by its webhook URL (`webhook_url`; one already saved is pointed at, not saved again, and refused under `webhook_url` when saved with another URL) or a new one made with the account's OpenBower connection (`new_signal: true`, its `columns` each named with its `source`; naming none, every output of the steps before it then the post's title and url, `default_columns`; `fields` names post fields instead; none, or a connection it can't use, is the coded 409 `ConnectionNeededResponse`: what's wrong, the client saying how to fix it; an older client's `api_url` / `api_key` is a 400 saying the key is now saved once); a new step at `rank`, or the watch's OpenBower step `step_id` (only where it sends and its columns change: it keeps its delivery timing, and every other setting, unless the body names `delivery`); a refusal about the body's own fields is a 400 keyed by its path (`name`, `step_id`, `columns[2].source`, `fields[1]`, `webhook_url`), anything else `{"detail"}`; a step not saved after the signal (a change meanwhile, the step removed) is the 409 `BowerConnectStepNotSavedResponse` (`step_not_saved`) carrying the saved signal (`signal_id`, `signal_name`) and the step's `column_map`, its words saying to point a step at it; each answered column carries its `source` (an item field or `{step, field}`); 201 `BowerConnectResponse` (?dry_run)
/v1/actions/<id>                                   GET/PUT/DELETE  one action by own id (a PUT leaving out a saved `fields` map, webhook `auth` / `webhook_id`, OpenBower `signal_id` or an LLM step's `connection_id` is a 400 `client_outdated`); a step's input map naming another step's output (`{step, field}`) is checked against the chain on every save (one order rule for every chain change, a move too: a step takes values only from steps above it), and DELETE of a step another one takes outputs from is a 409 `step_in_use` (`StepInUseResponse`: `detail`, naming the first steps in the way and counting the rest, and those `steps`; unlike the bare retryable 409 of a concurrent chain change)
/v1/actions/<id>/activity                          GET        run audit log ("activity", cursor; ?state= a comma list, ?finished=true|false (finished runs, or the live queue): with the completed_* window, a step page's outcome tab; reads one row past the page, so next_cursor is null exactly when nothing is left; the first page carries the summary, a projection of the watch summary's counts, except when finished or a row window is set)
/v1/actions/<id>/deliveries                        GET        delivery audit log (cursor, ?state=)
/v1/actions/<id>/move                              POST       move the step to `rank` (`StepMoveInput`: its place once moved; `?dry_run=true` checks it, saving nothing; `magpie watch action move`): 200 `WatchActionMutationResponse` (the moved step; the chain is renumbered, so a client reads it again), each step's id, settings and runs kept (posts partway through go on by the new order: `ChainMoveMixin.move`); a rank past the last step is a 400 under `rank`, an order that puts a step above a step whose values it takes (or below one that takes its values) a 400 `step_out_of_order`, a concurrent chain change the bare 409, as is a `from_rank` (where the client saw the step, optional) the step is no longer at
/v1/actions/<id>/test                              POST       Send test from a saved step with a receiver as saved (`magpie watch action test`): as the watch-scoped test above; a step with no receiver is a 400 `step_not_testable`, saved settings this server can't read (as the kind's own) a 400 `step_settings_unreadable`; throttled with the other tests; 200 `StepTestResponse`
/v1/actions/<id>/fields                            GET        what a step's input map can name (`/inputs`, its older path, still answers): the item's fields (the watch's source kinds' declared ones; for an OpenBower step, only those a cell can hold) and the outputs of the steps above it (`fields`, and `outputs`: each with its label and column type), by step id (`runs_after` is always false, kept for older clients) (`magpie watch action fields`)
/v1/actions/<id>/backfill                          POST       queue a backfill of this action (?dry_run= for a preview)
/v1/action-activity/<id>                           GET        one run by own id, with its post, feed and step joined in, the start of the post's own text (`excerpt`), the post's `journey` (each step of the watch's chain with its run for the post, one query on the unique run key), and for a delivery step its latest attempt (`delivery`, a `RunDelivery`) with this feed item's entry of what it sent (`delivery.item`, the delivered item, built in the serializer by `delivered_item_for`, read out of the stored body by the kind's own `delivered_item` reader, defined beside its body builder and read through `delivered_item.py`, by name (the body's own key order isn't kept), by the post's key, which the attempt records with its body (`WatchActionDelivery.entry_keys`, feed item id -> key; migration 0014 filled older rows from the posts still stored), so it outlives the post; each value cut at RUN_DELIVERED_ITEM_VALUE_LENGTH; a kind without a reader has no `delivery.item` and its body isn't loaded); a run's drawer, `magpie activity get`
/v1/activity                                       GET        what happened to posts across the account's watches (`?stage=` entered | filtered_out | delivered | failed | waiting, required; `?watch=` one of them, else 404; the summary's range, which waiting ignores; `?after=` an opaque (time, id) cursor, the time when a run was created for entered and when it finished for the rest, or for waiting the last run's id, `?limit=`): each row a post in a watch and its run (`ActivityListResponse`, side tables of watches, steps, posts and feeds). Each outcome is a fact about one run, never the chain as it is now (delivered: a delivery kind succeeded; entered: the run with no prior run, where the post came into the watch, since every other run names an earlier run of the post there: the one that caused it, or its entry); a page reads one slice per (state, kind) of `watchrun_acct_state_kind_idx` and stops at the page, entered reads the entries newest created first from `watchrun_acct_entered_idx`, waiting the queue newest first by id from `watchrun_acct_queue_idx` (`AccountActivityMixin`). An entered row is what the post's first step did (a step that neither filters nor delivers, an extract, is `passed`; a log is `delivered`); the post's journey is its run's detail
/v1/activity/summary                               GET        the range's figures across the account's watches (entered, the posts that came in, each once; filtered out, delivered, failed, each a run that finished; waiting is the queue now), each watch with something in the range by name (or `?watch=`'s), and the account's setup for a first-run guide (`ActivitySummary`)
/v1/activity/series                                GET        the summary's figures over time (`ActivitySeries`): a point per hour (a range of two days or less) or per day in the reader's time zone (`?tz=`, an IANA name, a 400 under `tz` otherwise; none is UTC), every bucket of the range present so the points add up to the figures, folded by the counts' own rule (`AccountActivityMixin.activity_series`, a grouped query over the same slices and one over the entries); `?watch=` and the summary's range as the others
/v1/action-deliveries/<id>                         GET        one delivery by own id
/v1/action-backfills[/<id>]                        GET        backfill jobs (list, cursor) + one job by own id

/v1/webhooks                                       GET/POST   saved webhooks in account, newest first (cursor); every read masks the target's secrets; POST `?dry_run`; a refusal is a 400 under its field (`name`, `url`, `auth.<kind>.<field>`, `headers.<name>`)
/v1/webhooks/<id>                                  GET/PUT/DELETE   one by own id; PUT keeps each optional field the body leaves out (method, headers, auth: missing means keep, `null` / `{}` sent means clear, `KEPT_WHEN_OMITTED`) and each secret sent back masked (only for the host it was saved for); `?dry_run`; DELETE while a step sends to it is a 409 `webhook_in_use` (`ResourceInUseResponse`, the Used by shape with its `kind`: `detail`, `watch_count`, the newest five `watches` with their step counts, `next_cursor` reading the rest from `/used-by`; `watches.operations.resource_steps`, under the row lock)
/v1/webhooks/<id>/used-by                          GET        its Used by: the watches with a step that sends to it, newest first, each with how many of its steps do (`ResourceUsedByResponse`: `watch_count`, a page of `watches`, ten by default, `?after=<next_cursor>`, `?limit=` up to `MAX_WATCHES_PAGE`, and `next_cursor`); the Edit drawer's Used by tab and the in-use delete
/v1/webhooks/<id>/watches                          GET        the watches with a step that sends to it, newest first, `?after=` / `?limit=`: the watch list's `WatchListResponse` (as `/v1/feeds/<id>/watches`; `magpie watch list --webhook`): the same watches as `/used-by`, in the watch list's shape
/v1/webhooks/test                                  POST       send a sample delivery to a target through the one test send (`watches.operations.send_test`, `WebhookTestOperation`), not recorded; 5s per phase, status only (body never read), throttled per user with every other test (`TEST_THROTTLE_SCOPE`, `WEBHOOK_TEST_THROTTLE_RATE`, 429); with `webhook_id` a masked secret is that saved webhook's; 200 `{ok, http_status, error, duration_ms}` whether or not it worked (a blocked IP literal is a 400 under `url`; a host resolving to a blocked address is a 200 with `error`)
/v1/connections                                    GET/POST   the account's connections, newest first (cursor, `?kind=`); every read masks the secrets (`***`, the vault never opened); POST `?dry_run`; a create is checked with the service first (`integrations.operations`: `ConnectionCheckOperation`, each kind's in `integrations/<service>/operations/check.py`, `openai_compat` for an LLM) and refused under the setting it's about, by its own name (`api_key`, `server_url`: the same name a check and a 409 `ConnectionNeededResponse` use); an account has one connection of a kind it keeps one of (a second is refused) and up to 20 of a kind it keeps several of (an LLM's, a Slack workspace's: the kind's `limit`), each with a `name` no other of its kind has (left out: its host, or a Slack workspace's name), `is_default` making an LLM the default (the first always is; one that finds another made the default meanwhile is saved as not the default, or a 409 when it asked to be); settings that don't parse are 400s under the setting's name
/v1/connections/<id>                               GET/PUT/DELETE   one by own id; PUT keeps a secret sent back masked only at the same server (scheme, host, port: `ConnectionSettingsBase.restored`, as a webhook's) and checks a new key or address before saving; a `name` or `is_default` left out keeps it, and the default can't be unset, only replaced by making another the default (409 when another was made the default meanwhile); `?dry_run`; DELETE disconnects only the connection as it was read for OpenBower (409 when another write came since); an LLM connection's is judged on its row under its lock, refused while a step names it (409 `llm_connection_in_use`; a Slack connection a step posts through, 409 `slack_connection_in_use`; each a `ResourceInUseResponse`), then for the default while the account has others (409 `default_delete_refused`: making another the default moves its steps), and for the last one while steps run on it as the default (409 `llm_connection_in_use`)
/v1/connections/<id>/check                         POST       Check now: what its service says now, kept as its report for a kind that keeps one and shown as a status (`ConnectionStatusResponse`; the coded 409 when it can't be used, kept unreachable); while a check of it is already running, the kept one with `checking`; under the `connection_check` throttle
/v1/connections/<id>/used-by                       GET        an LLM or Slack connection's Used by: the watches with a step that runs on it or posts through it (an LLM default's counts the steps that name no connection), newest first, each with how many of its steps do (`ResourceUsedByResponse`, `?after=` / `?limit=`); 404 for a kind no step uses
/v1/connections/<id>/watches                       GET        the same watches as the watch list's `WatchListResponse` (`?after=` / `?limit=`), for `magpie watch list --connection`; 404 for a kind no step uses
/v1/connections/check                              POST       what the service says of these settings, saving nothing; with `connection_id` a masked secret is that connection's; 200 the kind's check answer (`ConnectionCheckResponse`: `ok`, `answered` (it replied, ok or not, vs never reached), `error`, `field`, `duration_ms`; Slack's `SlackCheckResponse` adds the workspace it reached, `workspace` / `workspace_id`; an LLM's `LLMCheckResponse` adds the `models` it serves and, from its `suggest_fix` after a failed check, `answers_at`; an edit's check that reaches another account at its service than the connection's is refused under its secret); creates, edits and checks share the `connection_check` throttle (`CONNECTION_CHECK_THROTTLE_RATE`)
/v1/connections/statuses                           GET        each of the account's connections of a kind that keeps a report (`?kind=`, required; 400 for one that keeps none), up to the kind's limit, the default first for a kind that keeps one, then by name, with its status as last checked and the account at its service it last reached (`service_name`, a Slack one's workspace) (`ConnectionStatusListResponse`), calling no service; Settings' LLM and Slack lists
/v1/connections/<id>/slack-channels                GET        a Slack connection's channels the bot can see, by name (`SlackChannelListResponse`: id, name, private, whether the bot is in it; `complete` false when the list stopped short), for a step's channel picker; 404 for another kind; the coded 409 when Slack doesn't take the saved token or the app lacks a scope, a 503 (with `Retry-After`) when Slack asks to slow down, a 502 when it doesn't answer; under its own `slack_channels` throttle (`SLACK_CHANNELS_THROTTLE_RATE`)
/v1/connections/<id>/slack-users                   GET        the users in a Slack connection's workspace, not bots or deactivated ones, by name (`SlackUserListResponse`: id, name as people see it, real name, handle; `complete` false when the list stopped short), for a step's person picker; the same refusals as `slack-channels`, under its own `slack_users` throttle (`SLACK_USERS_THROTTLE_RATE`)
/v1/openbower/signals                              GET/POST   the account's saved OpenBower signals, newest first (cursor); every read masks the webhook URL (`scheme://host/***`, from the stored origin); POST creates one in OpenBower by `{name, columns: [{label, type}]}` with the account's connection (the name its label there), then saves it with the columns OpenBower made; `?dry_run` checks the name and the connection and makes nothing (`external_id` and `webhook_url` null, the columns as asked, `key` empty); refused under `name` (taken) or `columns` (none, two named alike, a label) before anything is made, the coded 409 (`ConnectionNeededResponse`) when the connection can't be used, a 502 saying the signal may exist there when OpenBower doesn't answer (check before retrying), a name taken between the check and the save saving it under the next free one (`Hiring leads 2`, the response's `name` saying so), never left made but unsaved
/v1/openbower/signals/import                       POST       an existing signal saved by `{name, webhook_url}` (no connection needed): OpenBower's id for it (`external_id`) from the URL's path, its columns read from OpenBower, the URL sealed in the vault; `?dry_run` reads the columns and saves nothing; refused under `name` (taken) or `webhook_url` (masked, the policy, not a signal's or answering as one, already saved, OpenBower's refusal), a 502 when OpenBower doesn't answer
/v1/openbower/signals/<id>                         GET/PATCH/DELETE   one by own id; PATCH sends only what changes (`{name?, webhook_url?}`, at least one): a new name, or a new URL for the same signal (a rotated token; its columns read again; the same server with the same columns replaces the secret in place); a URL left out stays, the masked stand-in is never sent back (refused as masked) (`?dry_run`); DELETE leaves it in OpenBower, and while a step sends to it is a 409 `openbower_signal_in_use` (`ResourceInUseResponse`, as a webhook's), refused under the row lock
/v1/openbower/signals/<id>/used-by                 GET        its Used by: the watches with a step that sends to it, newest first, each with its step count (`ResourceUsedByResponse`, ten by default, `?after=`, `?limit=` up to `MAX_WATCHES_PAGE`); its drawer's Used by tab and the in-use delete
/v1/openbower/signals/<id>/watches                 GET        the watches with a step that sends to it, newest first, `?after=` / `?limit=`: the watch list's `WatchListResponse` (`magpie watch list --signal`)
/v1/openbower/signals/<id>/refresh                 POST       its columns read again from OpenBower; creates, imports, edits and refreshes share the `openbower_signal` throttle (`OPENBOWER_SIGNAL_THROTTLE_RATE`)
/v1/slack/app                                      GET        Slack's Create New App page with OpenMagpie's app manifest filled in (`SlackAppResponse`: `create_url`, built from `integrations/slack/manifest.yaml` by `slack/manifest.py`, and the app's `bot_name`), for Settings' New connection; calls nothing

/v1/engines                                        GET        the account's LLM connections, the default first: each one's name, engine, reachability and models as last checked (`checked_at`, `checking`), calling no LLM except once for a default never checked (a signup's), with no check running (`EngineListResponse`)
/v1/source-kinds                                   GET        registered source kinds + whether each needs setup
/v1/instance                                       GET        deployment mode, OPENMAGPIE_DEPLOYMENT (public, no auth classes)
/v1/waitlist                                       POST       a waitlist signup from the marketing site (public)
/v1/telemetry                                      GET/POST   the instance's telemetry mode (read by any user; set by an account owner)
/healthz                                           GET        DB + cache pings + product version (public)

<code>                                             GET/HEAD   short-link redirect (302), SHORTLINK_HOST root only (not the API host)
```

## Cache-backed state pattern

When persisting structured state in `django.core.cache`:

- **Define a Pydantic model for the bag.** Never write raw `dict[str, Any]` directly into the cache.
- **Encapsulate I/O in a `Store` class** with `get` / `put` / `delete` statics. `Store` picks the TTL off the state's phase so callers don't pick TTLs by hand.
- **Views own the HTTP surface and auth checks. Store owns shape + I/O.** Views never reach into `cache` directly.
- Lifecycle transitions return a new state via a method on the model (e.g. `state.complete_with(...)`), preserving carried-over fields. The view writes the result back via `Store.put`.
- Example pairing: `core/auth_api/device_session_store.py` (state + Store) plus `core/auth_api/device_sessions.py` (views).

## Locks & scheduling

- **`common.locks.named_lock`** is the cache-backed try-lock primitive; it yields a `LockLease` (truthy iff acquired). A lock's `timeout` is a LIVENESS lease, not a total-work budget: a holder expecting to run long calls `lease.renew()` as it makes progress to re-stamp the TTL, so the lock survives a long-but-live run while a crashed holder frees after one window (etcd/k8s-Lease pattern). No fencing tokens: on these paths a brief overlap only costs redundant idempotent work, never corruption.
- **`common.locks.poll_lock`** uses that: `poll_feed` renews per source, so a feed of ANY size polls under one held lock (`POLL_LOCK_TIMEOUT_SECONDS` is the per-source liveness window). The poll loop stops early if a renew reports the lease was lost (another worker took over); per-source watermarks make that non-destructive.
- **`common.locks.job_lock`** (app-qualified key `<app>.<command>`) backs `common.commands.SingleFlightCommand`: a scheduled command self-skips (logs) when a prior pass is still running, so plain cron is penalty-free. The lock is a short lease (`JOB_LOCK_LEASE_SECONDS`, minutes) that `execute` keeps alive with a `common.lease_renewer.LeaseRenewer` (a daemon thread re-stamping the lease every third of its window) for the life of the pass, so a pass killed without unwinding (SIGKILL, OOM, its container recreated) frees within one window on its own; the renewer gives up after `JOB_LOCK_MAX_HOLD_SECONDS` so a hung-but-alive pass can't strand the job; `clear_job_locks` is the immediate manual release. A lost job lease is logged and the pass CONTINUES (the opposite of the poll lease's yield): single-flight is a convenience, and every job tolerates an overlapping pass through its own data-level fence (CAS claims, `poll_lock`, `digest_flush_lock`). A job that could not tolerate one gets its own lock, never a reliance on single-flight.
- **Lock setting names state the renewal model.** `*_LEASE_SECONDS` is a liveness window a holder renews while it runs (the job lock); `*_TIMEOUT_SECONDS` is a fixed TTL nobody renews, sized above the critical section (`FEED_SET`, `PATH_CHAIN`, `REFRESH_TOKEN`, `DIGEST_FLUSH`, `CONNECTION_CHECK`). `POLL_LOCK_TIMEOUT_SECONDS` is renewed and misnamed; it is renamed with the feed-lease migration (see `common.lease_renewer`).
- **`common.locks.path_chain_lock` / `feed_set_lock`** serialize chain / source-set mutations on one entity. Acquire OUTSIDE the transaction.
- **`common.locks.connection_check_lock`** marks one connection's check in flight (Check now, the background pass, `engine_status`): a second check of it while held answers `checking` and calls nothing, and `connection_checks_held` reads who's being checked without taking it. Held across the one network call, never inside a transaction; a lapse costs one redundant check, and of two overlapping checks of one version the last to finish is kept.
- **`common.locks.digest_flush_lock`** serializes one digest window's flush (`process_due_digests` skips a held window): the gather has no claim fence, so this, not the job lock, is what keeps an overlapping flush pass from emitting a batch twice.
- **`select_for_update`** (not a cache lock) is used where the lock must compose with the caller's transaction (the digest window row).
- `make up-jobs` / `down-jobs` run the background tickers (poll, trigger, drain, flush, `clean_deleted_feeds` every minute to delete deleted feeds' items in batches, `check_due_connections` every minute to check the LLM and Slack connections whose report is due, `process_due_backfills`, `send_outbound_emails`, `emit_telemetry_heartbeat`, plus daily `clear_expired_tokens` (dead OAuth tokens) and `clean_orphaned_secrets` (vault secrets nothing points at) sweeps) with pid+log under `.jobs/` (gitignored). `make local-tick` runs one pass of each stage now.

## Auth + identity

### Tokens

- **Issued by `django-oauth-toolkit`.** We don't drive its grant flows. `TokenService.Global.mint_pair(user)` (`auth_api/services/tokens.py`) is the one seam that creates an `AccessToken` + `RefreshToken` pair against the singleton `magpie-cli` `Application` (public client). `TokenService.Global.rotate(refresh_token)` is the one rotation path (the CLI's bearer refresh and the browser's cookie refresh): a try-lock per token, then, in one transaction, a conditional revoke (`UPDATE ... WHERE revoked IS NULL`; only the request that flips it mints) and a re-mint. The old access token is cut to `ROTATION_GRACE_SECONDS` (30s), not deleted, so requests already in flight with it land. Each sign-in starts a token family (`RefreshToken.token_family`) and rotation keeps it; every refresh token has one (migration `auth_api.0003` backfilled tokens from before families, and `revoke_family` refuses None, which would match every NULL row). Refusals are `RefreshRefused`: 409 `refresh_in_flight` for a rotation in flight or a token rotated within the grace window whose family still has a live successor (the caller retries; the browser keeps its cookies), 401 for an unknown token, a replay after the window, or a refresh token older than `REFRESH_TOKEN_EXPIRE_SECONDS` (`expired_refresh_token`; the window restarts on every rotation, and `refresh_ttl_seconds()` also sets the refresh cookie's lifetime). On a 401 the browser's cookies are cleared. Replaying a rotated-away token after the grace window is treated as theft: `revoke_family` revokes every refresh token in that family and deletes its access tokens, signing out every holder. Revocation is `revoke(access_token)` (deletes the access row + revokes its paired refresh) and `revoke_refresh(refresh_token)`.
- **OAuth Application bootstrap**: `manage.py bootstrap_oauth_app` is idempotent and runs inside `manage.py prepare_database` (`make local-migrate`, the quickstart, a self-hosted install's `setup`). Creates the `magpie-cli` Application; the client_id is irrelevant to our flow.

### One token model, two delivery mechanisms

- **Browser** holds the access-token value in an HttpOnly `auth_token` cookie (path `/`) and its refresh token in an HttpOnly `auth_refresh` cookie scoped to the session routes (`refresh_cookie_path()`, `/v1/auth/session`, which holds only refresh and logout), plus a non-secret `auth_session` hint on `/`, all set by `auth_api.cookies.set_session_cookies`. We do NOT use Django's session middleware for auth; the cookies literally carry the OAuth token values. The access cookie lives as long as the access token (an hour by default); the refresh cookie and the hint live as long as the refresh token. The web app's middleware can't see `auth_refresh`, so it gates on the hint. The web app's request funnel refreshes on a 401 and replays the request, so the hour is invisible to the user.
- **Cookie scope is checked at startup.** `common/session_scope.py` (run from `CommonConfig.ready()`, so every process) raises `ImproperlyConfigured` when `BASE_URL` and `APP_BASE_URL` are on different hosts and `AUTH_COOKIE_DOMAIN` doesn't cover both, naming the value to set. Ports don't count. A hosted deployment is exempt, and so is a server with no `APP_BASE_URL` (a self-hosted install, `DJANGO_ENV=selfhost`): the app and API share the install's one address, whatever it's reached at.
- **Cookies are Secure as configured, or by the request.** `AUTH_COOKIE_SECURE=auto` (selfhost's default, `None` in settings) makes them Secure exactly when the request came over HTTPS (`auth_api.cookies.cookie_secure`), so an install served over plain HTTP at its IP keeps its session and one with a domain gets Secure cookies.
- **A self-hosted install serves any Host unless `ALLOWED_HOSTS` names some** (`conf/settings/selfhost.py`); named, its own names (`core`, `localhost`, `127.0.0.1`: its health check and the web app's server) are kept. Who can reach it, sign up and send where is the operator's call (`ACCOUNTS_SIGNUP`, `ALLOWED_HOSTS`, the `WEBHOOK_*` / `SOURCE_*` gates), not a default this code picks.
- **Links into the app follow the request when `APP_BASE_URL` is unset** (`common.web_urls.app_base` / `app_url(path, request)`): the CLI's device sign-in link is the address the CLI reached, behind the install's proxy its `X-Forwarded-Host` and `-Proto`.
- **Sign-up is open unless `ACCOUNTS_SIGNUP=first`** (`accounts.constants.AccountsSignup`, `UserService.Global.signup_open()`): `first` takes only a server's first account, then refuses with 403 `signup_closed`. `/v1/instance` says `signup_open` and `first_account` (no account yet), which the web app follows: the hosted site answers both false without reading the database, and a server that can't read its database answers both null (couldn't read) rather than a guess, leaving the decision to the client.
- **Only dev relaxes the guards.** `settings.IS_DEV` (`DJANGO_ENV=local`) is the one environment where `.env.example`'s encryption key, every installed plugin, `seed_quickstart` and a lock clear without `--yes` are allowed; every other environment (`IS_CLOUD`, `IS_SELFHOST`, anything new) is locked down by `not IS_DEV`.
- **CLI** holds the same kind of value in `~/.magpie/config.json` and sends it as `Authorization: Bearer <token>`.
- **Lookup** is unified: `auth_api.authentication.BearerOrCookieAuthentication` checks the Bearer header first, then the `auth_token` cookie. Registered globally via `REST_FRAMEWORK.DEFAULT_AUTHENTICATION_CLASSES`.
- **Personal access tokens** (`auth_api.CliToken`, the headless CLI login) are a third credential, a long-lived `mgp_...` bearer, hashed at rest. `PersonalAccessTokenAuthentication` is registered *ahead* of `BearerOrCookieAuthentication`: it owns the `mgp_` prefix and returns `None` for everything else, so non-PAT bearers + cookies fall through. A PAT-authed request carries `request.auth == CLI_TOKEN_AUTH`, which views use to forbid PAT-only-disallowed actions (minting more tokens).

### Auth URL surface

```
/v1/auth/signup                          POST   browser  signup + cookie
/v1/auth/login                           POST   browser  login + cookie
/v1/auth/session/refresh                 POST   browser  rotate the refresh cookie, re-set the session cookies
/v1/auth/session/logout                  POST   browser  revoke the session's tokens + clear the session cookies
/v1/auth/logout                          POST   either   bearer logout (a cookie logout here can't see the refresh cookie)
/v1/auth/me                              GET    either   {user} (IsAuthenticated)

/v1/auth/tokens/refresh                  POST   CLI      rotate bearer pair
/v1/auth/tokens/revoke                   POST   CLI      bearer "logout"

/v1/auth/cli-tokens                      GET    either   list the user's personal access tokens
/v1/auth/cli-tokens                      POST   session  mint a PAT (rejects PAT auth: no PAT->PAT)
/v1/auth/cli-tokens/{id}                 DELETE either   revoke one PAT (owner-scoped)

/v1/auth/device-sessions                 POST   CLI      start handshake
/v1/auth/device-sessions/{id}            GET    CLI      poll (header: X-Device-Secret)
/v1/auth/device-sessions/{id}/info       GET    browser  audit metadata (IsAuthenticated)
/v1/auth/device-sessions/{id}/deny       POST   browser  decline (IsAuthenticated)
/v1/auth/device-sessions/{id}/complete   POST   browser  authorize (IsAuthenticated)
```

### Permission gating principle

- `permission_classes = [IsAuthenticated]` when the view needs an **identified user** (`/me`, `/device-sessions/{id}/info`, `/deny`, `/complete`).
- Open (`permission_classes = []`) when the endpoint consumes whatever credential is presented (logout, revoke, device-session poll, healthz, `/v1/instance`). The ways to obtain or extend a session (signup, login, device-session create, both refresh endpoints) are open too, but carry `AccountsOffered` (below).
- `authentication_classes = []` too when a dead credential must not turn the response into a 401: signup, login, device-session create, refresh, logout, and `/v1/instance` (read before the client knows if anyone is signed in). A stale cookie must never fail a sign-in.
- `AccountsOffered` (`auth_api/permissions.py`) on every way to obtain or extend a session: signup, login, device-session create, `/v1/auth/session/refresh`, `/v1/auth/tokens/refresh`, and minting a CLI token (POST only on `/cli-tokens`). A hosted deployment (`OPENMAGPIE_DEPLOYMENT=hosted`) refuses them with 403 `hosted_deployment`. Logout stays open.
- Logout/revoke are intentionally open: gating breaks cleanup of stale credentials, which is exactly when callers need them most.

### CSRF defense for cookie auth

`BearerOrCookieAuthentication.authenticate` enforces an Origin-check on cookie-auth non-safe methods (anything other than GET/HEAD/OPTIONS/TRACE), via `auth_api.authentication.enforce_cookie_origin`. Bearer requests are exempt. The allowed Origin list is the request's own origin (the API's, which on a self-hosted install is also the app's), `APP_BASE_URL` when set, and `CORS_ALLOWED_ORIGINS` (`_allowed_origins(request)`); `CSRF_TRUSTED_ORIGINS` is not consulted. Per-view `permission_classes` do not need to re-check this. The two cookie-reading views that run with `authentication_classes = []` (refresh and logout, which must work while the access cookie is dead) call `enforce_cookie_origin` themselves; `/v1/instance` also skips authentication but is GET-only and reads no cookie.

### Device-flow handshake

`auth_api/device_sessions.py` is cache-backed via the cache-state pattern above. Pending TTL is 15 min; completed TTL is 5 min so leftover tokens don't linger after the CLI picks them up. Three secrets with deliberately separate roles (RFC 8628):

- **`session_id`**, public, in URL. Identifies the session; leaking it alone gives nothing.
- **`device_secret`**, CLI-only bearer for polling. Returned ONCE at create, stored as SHA-256 server-side. Required header on every poll.
- **`user_code`**, short human-typed code. Gates `POST /complete` so a phished browser can't authorize an attacker's CLI without seeing the code the attacker's terminal shows.

### Cross-app access

`auth_api` consumes accounts data through services only (`accounts.services.{UserService,AccountService,UserProfileService}.Global.*`). The signup multi-step (User + Account + UserProfile in one transaction) lives in `auth_api/operations/signup.py` as `SignupOperation`.
