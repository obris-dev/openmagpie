# cli/AGENTS.md

Conventions for the `magpie` CLI. Cross-cutting rules live in [../AGENTS.md](../AGENTS.md).

## Stack

Typer + httpx + Pydantic + PyYAML. Binary name: `magpie`. Config: `~/.magpie/config.json` (mode `0600`, Pydantic-validated). YAML is the on-disk format for config blobs the CLI feeds the server (e.g. feed source sets, watch action chains); the server only speaks JSON. Convert with `yaml.safe_load` at the CLI boundary.

## Config shape

The on-disk file is a multi-env wrapper, not a flat Config:

```json
{
  "active_env": "local",
  "envs": {
    "local": { "server_url": "http://localhost:8000", "access_token": "...", ... }
  }
}
```

`load()` returns the active env's `Config`, so call sites stay on `config.access_token` etc. and don't see the wrapper. New envs (e.g. a future `cloud`) drop in as additional keys under `envs` without a file-format break.

Default `local` env: `server_url = "http://localhost:8000"`. Any other env name set as `active_env` without a corresponding `envs` record raises rather than silently fabricating defaults.

## Layout

```
apps/cli/src/openmagpie/
  routes.py          # path constants (routes.auth.tokens.refresh, ...)
  constants.py       # wire-level enums (DeviceSessionStatus, BEARER_SCHEME)
  http/              # MagpieClient transport (__init__.py, auto-refresh inside _refresh); errors.py, identity.py
  api/               # SDK-style resource clients with Pydantic models
  context.py         # AppContext (config + http + api)
  config.py          # Pydantic-validated config; concurrent-safe save()
  commands/          # Typer subcommands. Thin orchestration only.
```

## Command shape: positionals, scope flags, observability

The command tree splits by how data is used, not by ORM containment.

- **What one parent OWNS nests** (real containment): `feed` + `feed source` + `feed item`, `watch` + `watch action`. This holds whether the child is operator-authored config (`source`, `action`) or server-produced content (`item`, read-only: `list` / `get`, no create / edit / delete). It is a part of exactly one feed/watch, so you address it under that parent.
- **Action-associated nouns you address flatly are top-level**, filter-first, scoped by a flag, never walked through their parents: `activity`, `delivery`, `backfill`. Runs/delivery audit span an action over time (not part of its definition); a backfill JOB is queued for an action but addressed by its own id (`status`/`list` aren't watch- or action-scoped). All three back onto parent-qualified `action-*` routes yet stand on their own rather than nesting under `watch action`. (`backfill` also has a `submit` mutation — `--action`/`-a` scoped — but the flat placement follows from how its reads are addressed.)

Argument rule, uniform across every noun:

- **A bare positional is the resource's OWN id.** It never changes meaning between verbs under one noun.
- **A scope flag appears only when the command has no own id to act on** (`list` / `add` / bulk `set`). A verb that is meaningful on BOTH one row and the whole set (`feed source seek`: move the polling watermark), or on a row and on one not made yet (`watch action fields`: an action's id, or `--watch --kind` for one not added), accepts either the own-id positional or the scope flag, exactly one required, and refuses both / neither up front (a usage error, exit 2). See the short-flag map below. (`set` = declaratively replace a whole COLLECTION by scope, e.g. `feed source set --feed`; it is NOT the single-resource mutation, which is `edit` by own id. Don't name a one-resource edit `set`.) One value inside a resource's config is `config <own_id> [key] [value]` (`watch action config`): no key shows the config, a key and value change that one value through the same preview and confirm as `edit`, and `null` sets a setting back to its default (read off the schema's model; an entry of a map of text keeps `null` as text). Where a step sends is the one exception: its own `url` and its saved resource's id (`webhook_id`, `signal_id`) are two sides of one choice, so setting one clears the other (the schema's `RESOURCE_FIELD` / `OWN_TARGET_FIELDS`), said in a note, and its own `url` is always a secret. `--secret` marks a secret value: never taken from argv, only piped or typed hidden, kept as text. The caller says so (only they know a new value is secret); a key whose current value comes back masked is refused without it, a guard that never decides alone. A setting made of several values with one secret among them is its own verb, set as a unit (`watch action auth <id> bearer|basic|api-key|none`: the options name the plain values, the secret is read hidden).
- **Own-id mutations (`get` / `edit` / `delete`) take only the own id; the server resolves the parent and guards account scope** (e.g. `feed source delete <source_id>` deletes by id, with the server confirming the source belongs to a feed you own). The confirm prompt names the resolved resource itself, not its parent, when the wire carries no parent label (e.g. `SourceWire` has no feed name). The parent is a guard, never an id you have to look up first.
- **`delete` is the single destructive verb on every noun** (`feed` / `watch` / `feed source` / `watch action` / `webhook` / `connection` / `openbower signal`). There is no `remove`: a child belongs to exactly one parent and isn't detachable, so removing it from the set IS deleting its row. One verb, predictable for humans and LLM callers. The one exception is `auth token revoke`: a token is revoked, not deleted.
- A scope flag is also forced when a resource is not addressable by its own id in the data layer. `WatchAction` and `Source` are both id-addressable (`watch action delete <action_id>` / `feed source delete <source_id>` need no scope, resolved via `/v1/feed-sources/<id>`); for any future resource that isn't, prefer adding id-only resolution over forcing the caller to supply a scope id.

Short flags are decided once here, not per command. A flag gets a short only when it is unambiguous and frequently typed; long-only is fine, and inventing a short for symmetry is not.

| flag | short | note |
|---|---|---|
| `--file` | `-f` | reserved for file / config input, everywhere |
| `--output` | `-o` | reserved for the output-file destination (write to a file instead of stdout), everywhere; live on the `template` commands, `feed source export`, every `get` / `list`, and `watch connect-bower --template`. NOT a format selector |
| `--watch` | `-w` | scope (config commands; observability is action-scoped only, see below) |
| `--action` | `-a` | scope; on `watch connect-bower`, the action sent to the signal instead of adding one |
| `--state` | `-s` | filter, on subcommands |
| `--server` | `-s` | global, root callback only (passed before the subcommand); a connection's address is `--url`, so it never shadows this. Typer scopes it apart from the subcommand `--state`, so there is no parse clash, but don't mint a third `-s` |
| `--limit` | `-l` | page size on every list / observability view (rows per fetch; the prompt-paged loop fetches this many per confirmed page, not a grand total). ONE short everywhere |
| `--rank` | `-r` | position in the chain, `watch action add`, `watch action move` (its place once moved), `watch connect-bower`, and `watch action fields` for an action not added yet |
| `--dry-run` | `-n` | preview-only, on the create / edit / set / move mutations |
| `--yes` | `-y` | skip the confirm prompt; required when stdin is not a TTY so a pipe can't silently mutate |
| `--feed` | none | no good short once `-f` is files; scope on `feed source` / `feed item` ops, and on `watch list` (the watches that read a feed, via `GET /v1/feeds/<id>/watches`) |
| `--webhook` | none | scope on `watch list` (the watches with a step that sends to a saved webhook, via `GET /v1/webhooks/<id>/watches`); `-w` is `--watch` |
| `--signal` | none | scope on `watch list` (the watches with a step that sends to a saved OpenBower signal, via `GET /v1/openbower/signals/<id>/watches`); one scope flag at a time |
| `--connection` | none | scope on `watch list` (the watches with a step that uses a connection: an LLM it runs on, the default's counting the steps that name none, or a Slack workspace it posts through, via `GET /v1/connections/<id>/watches`) |
| `--search` | none | a name filter on an unpaged list, applied in the CLI (`connection slack channels` / `slack people`: Slack's lists have no name filter); `-s` is `--state` / `--server` |
| `--after` | none | cursor, rarely hand-typed; `-a` is `--action` |
| `--window` | none | the `summary` preset; long-only (`-w` is `--watch`) |
| `--format` | none | config-doc output serialization (`yaml`/`json`) on the `template` / `export` commands. NOT the observability format selector (that is `--jsonl`, a data-row stream, not a document) |

`--list` is RETIRED by the reshape, freeing its short: the `summary` vs `list` subcommand split replaced it, so `-l` is now `--limit` everywhere.

**Every read offers machine output.** Uniformly across `feed` / `watch` / `webhook` / `connection` / `llm` / `openbower signal` / `activity` / `delivery`, every `get` and `list` view renders a human table by default and accepts `--jsonl` (NDJSON: one object per row, or the single object for `get`) + `-o <file>` (write there instead of stdout). New read commands MUST carry both. Single-object `get` and the whole-set lists (`feed source`, `watch action`, `llm`, `connection slack channels`) are single-shot: `watch action`, `llm`, `connection slack channels` and `slack people` are one call each (the server reads Slack's pages itself, up to 1,000 channels or 2,000 people, and says when the list isn't complete), and `feed source` reads every page (`FeedApi.list_sources`, `?limit=1000` following `next_cursor`) before rendering, since export -> set must see the whole set; the cursor-paginated lists (`feed`, `watch`, `webhook`, `connection`, `openbower signal`, `feed item`, `activity`, `delivery`, `backfill`) page as below. (`backfill` is a flat top-level async-job noun: `submit` scopes the action via `--action`/`-a`, `status <job_id>` / `list` address the job by its own id.)

**Exception -- `activity export` is file-only.** An export is an *artifact* (hand a file to a spreadsheet / Claude), not a browseable read view, so it inverts the contract above: `-o <file>` is REQUIRED (it never streams to stdout), and `--jsonl` selects the file's FORMAT (NDJSON instead of the default CSV) rather than toggling a stdout stream. `magpie activity export -a X --jsonl | jq` is therefore intentionally unsupported -- use `magpie activity list -a X --jsonl` for the stdout-streamable view. A future `delivery export` follows this same file-only shape. This is the ONLY read-surface command exempt from the "accepts `--jsonl` + `-o`, streams to stdout" rule; new browseable views still MUST carry both.

The paginated views render a human table by default. **Paging follows the terminal, not the format.** On an interactive TTY (and not `-o`), the view is PROMPT-PAGED: render a page, then `Fetch next page? [Y/n]` (Enter advances), looping until the user declines or the cursor runs out, with earlier pages in the terminal's scrollback (each page is its own table, so there is no cross-page alignment problem; no bespoke `n`/`p` keys). This applies to BOTH the table and `--jsonl`. Table pages carry a `Page: <n>` marker (blank line, marker, table directly below); `--jsonl` gets NO marker (it would corrupt the NDJSON), so the prompt itself delineates its pages. `--jsonl` emits one NDJSON object per row (no bespoke `--format`: `--jsonl | jq` owns custom shaping); `-o`/`--output` only chooses *where* output goes (a file instead of stdout, the reserved meaning above), never *what format*. Off a TTY (piped, redirected) both the table and `--jsonl` print a single page plus a `Next page: --after <cursor>` hint (on stdout for the table, on stderr for `--jsonl` so stdout stays pure NDJSON). Scripted pagination uses `-o <file>` (always single-page): the page's rows go to the file, which **frees stdout to carry the next cursor** (the bare cursor, empty when none remain; treat it as opaque: it is a row id for most lists but an encoded time + id for `feed item`, and the server refuses a hand-built one there), so `next=$(magpie ... --after "$next" -o page)` loops with `--after`. The cursor is on stdout-because-the-data-was-redirected, NOT stderr (stderr is for diagnostics; a value a script depends on must be a real channel, not a scraped log line). Phase 3 layers on top: a richer `$PAGER` (`less`) browsing view (lazy cross-page fetch, scroll-back + search across the whole set) and `--follow` (live tail, dedupe by id, Ctrl-C stops).

Today `activity` and `delivery` are **action-scoped only** (`--action` / `-a`): the runs and deliveries endpoints are addressed by the action's own id in the path, with no watch-level rollup or `?watch=` filter. A watch-scoped observability view (`--watch` on `activity` / `delivery`) needs a new aggregate endpoint and is deferred to Phase 2; until then `-w` is a scope flag for the config commands (`watch action list --watch`) only.

What an account saves for an outside service nests under the service's name,
as its API does (`/v1/openbower/signals`): `magpie openbower signal template |
create | import | list | get | edit | refresh | delete` (`create` from a YAML
file or `$EDITOR`, as `feed`, `watch` and `webhook` do). An operation beyond the noun's CRUD
is its own verb, as its route is (`import`: `/v1/openbower/signals/import`). The service's connection stays `magpie
connection` (any kind: one OpenBower, several LLMs). What steps use from a kind's connections is a noun of its own,
named for the service, beside them: `magpie llm list`, the models a step can run on, read from the LLM connections'
reports (`GET /v1/engines`). What one connection of a kind lists from its service is a subgroup of `connection` named
for the kind, its route nested under the connection: `magpie connection slack channels <connection_id>`
(`GET /v1/connections/<id>/slack-channels`) and `slack people` (`/slack-users`); each refuses a connection of another kind before any call.

Every noun now follows this shape; new commands MUST too. The one exception is
tool-level meta-verbs that act on the CLI ITSELF, not a server resource: `magpie
version` and `magpie upgrade` are bare top-level commands (registered via
`app.command(...)`, not `add_typer` noun groups), since there's no resource to name.

## AppContext

Built once by the root Typer callback into a `contextvars.ContextVar`. Subcommands pull it via `app_ctx()` / `app_api()` / `app_config()`. No `ctx: typer.Context` threading in command signatures.

```python
ac = app_ctx()
me = ac.api.auth.me()            # resource-style access
ac.sign_in(token_bundle)         # credential mutation through AppContext
ac.sign_out()                    # returns bool: server-side revoke success
```

- `AppContext.sign_in(bundle)` and `sign_out()` own credential mutation. `Config.apply_credentials` / `clear_credentials` are the primitives both `sign_in` and `MagpieClient._refresh` call.
- `sign_out()` returns `bool`: local cleanup is unconditional; the bool surfaces whether server-side revoke also succeeded so commands can warn the user when the token may still be live.
- **Personal access tokens (headless login).** `sign_in_with_token(raw_token)` is the no-browser path (`magpie auth login --token`): it stores a long-lived `mgp_...` token via `Config.apply_personal_access_token` (which leaves `refresh_token` empty so the http layer sends the PAT directly and never tries to rotate it). A PAT is NOT revoked on `sign_out` (it is a durable, reusable credential); end its life explicitly with `magpie auth token revoke`. The secret is read from piped stdin or a hidden prompt, never an argv value.
- **`MAGPIE_TOKEN` is an AMBIENT credential.** `MagpieClient._ambient_token()` reads it on every request: when set it's the bearer (precedence over the stored login), and it's never persisted or refreshed (`_ensure_fresh_token` and the 401-retry both no-op for it). Whatever value it holds is sent as-is, so it should be a long-lived PAT, a short-lived session token would expire here un-refreshed (unlike a login-stored one, which rotates). So a box can `export MAGPIE_TOKEN=...` and skip `auth login` entirely, the standard env-var pattern (gh's `GH_TOKEN`). The commands are env-aware: `login` REFUSES while it's set (gh-style, the env token and a stored login are mutually exclusive), `logout` warns it keeps authenticating until unset, and `status` shows `Auth: MAGPIE_TOKEN (environment)`. `MAGPIE_TOKEN` is therefore NOT a `--token` input source (login would refuse first); `auth login --token` reads stdin or a hidden prompt.

## HTTP transport

- `MagpieClient` in `http/` is pure transport. Adds the server base URL + Bearer header.
- **TLS verification is explicit** on the underlying `httpx.Client` (`verify=_VERIFY_TLS`). Don't rely on httpx's default. `MAGPIE_INSECURE_SKIP_TLS_VERIFY=1` opts out for corporate-MITM scenarios.
- **Two refresh triggers, both transparent to callers:**
  1. **Proactive (local clock).** `_ensure_fresh_token` rotates when within `REFRESH_LEEWAY_SECONDS` of expiry.
  2. **Reactive (server 401).** `_authed_request` does a single-shot refresh-and-replay when an authenticated request returns 401, covering server-side early revocation (admin force-logout, key rotation, user revoking from another device). Single attempt only; the absence of a loop is the guard.
- **Unauthenticated POSTs (`with_auth=False`) skip the retry path** because there's no token to refresh. Used by `/tokens/refresh` itself (would loop) and pre-login endpoints.
- **Refresh failure: only 401 clears local creds.** Other non-2xx raise `ApiError` without clearing; a network blip or 5xx shouldn't sign the user out.
- **`ApiError.__str__` deliberately OMITS the body.** Response bodies can carry tokens (the refresh-rotation path echoes them on success, a misbehaving server might echo them on failure too). Callers that want body info access `e.body` and own the print/redact decision.

## Typed boundaries (where `Any` / raw `dict` is allowed)

Resource clients in `api/` **return parsed Pydantic models, never raw
`dict`**. A method that does `return self._http.get(...)` straight to the
caller is a bug: parse the `raw` through a model first (see
`api/auth.py`, and `WatchListResponse` / `WatchMutationResponse`
in `api/watch.py`). The point is that a command author reads response
shapes from the CLI's own models, never by diving into the server.

`Any` / `dict[str, Any]` is allowed in exactly three places, and only
these:

1. **The `http/` transport seam.** `get` / `post` / `_handle` return
   `Any` because the raw layer genuinely can't know the shape. Typing
   happens one layer up, in the `api/` client. Don't fake a type here.
2. **The opaque request body.** User-authored config (YAML → `dict`) is
   posted to the server-as-sole-validator. Typing it CLI-side would mean
   mirroring the server's Pydantic registry and re-versioning on every
   new action kind, the drift the dry-run design exists to avoid. The
   honest type for "arbitrary config we deliberately don't validate
   here" is `dict[str, Any]`.
3. **Polymorphic error bodies.** `ApiError.body` / `_flatten_errors` walk
   a genuinely variable structure (DRF nested dict, structured error, or
   plain text).

Everything else, command args, helper params, AppContext, gets a real
type. A new `Any` outside the three cases above needs a one-line comment
justifying why the shape is genuinely unknowable, or it's wrong.

## Steps newer than this CLI

**A step this CLI can't read never fails the whole read.** Every step parses through the shared wire models, which read a step whose settings don't fit this version's model (a newer server's shape) with `config` None and `config_unreadable` set (`_BuiltinActionWire`, a tolerant reader; `config_unreadable` is never sent, and `--jsonl` adds `config_unreadable: true` so a script can tell it from a corrupt null), so the rest of the watch reads. Such a step says so in the version's terms (`commands/watch/_newer_steps.py`: "they're newer than this version", with the hint "Are you on the latest? Run `magpie upgrade`."), never "corrupt" (that's a stored config the server sends as null). Every edit of it is refused before anything is sent, `-f` included (`watch action edit`, `config`, `auth`, and a whole-watch `edit` holding one, which names each such step); a command editing one step reads it through `editable_step`, which refuses: this version doesn't know the step's kind of settings, so the way to change it is to upgrade. A command that sends none of the step's settings this version read still works on it (`watch action move`, `delete`, `test`, `pause` / `start` (and `resume`, its hidden alias), and `connect-bower --action`, which the server applies to its own read of the step). Every `watch` and `watch action` verb is one or the other in `tests/test_newer_steps.py`, so a new verb is classified on purpose.

## Structured CLI identity (not User-Agent parsing)

The CLI sends a structured `client_info()` payload on the device-flow `/create` body. The authorize page renders those fields directly. **Do not parse User-Agent strings server-side for product behavior.** UA exists for log visibility only.

```python
{"name": "magpie-cli", "version": __version__, "hostname": socket.gethostname()}
```

OS / Python runtime details are intentionally OUT: they're noise on a security UI and we don't audit them.

## Per-request headers

`MagpieClient.get` / `post` accept an optional `headers` parameter for one-off concerns like the device-flow `X-Device-Secret` polling proof. Resource clients in `api/` build those at the call site rather than threading them through the client.

## List output: `console.table` + the `--columns` projection

`console.table(rows, columns)` is the underlying renderer (labeled header,
aligned divider, truncation) for every tabular surface; don't hand-roll
`console.log(f"  {a} | {b}")` rows. Two layers sit on it:

- **List views** (feed / watch / webhook / connection / llm / feed item / feed source / watch action /
  watch action fields / activity / delivery / openbower signal / backfill / auth token / connection slack channels / slack people) render through the dot-path `--columns` mechanic in
  `commands/_shared/columns/` (`extract.py` parses a `HEADER:path` token and
  renders a cell from the row's JSON; `options.py` declares the flag family;
  `render.py` is the emit, `_emit_columns_paginated` / `_emit_columns_items`).
  A view declares its defaults as `col("HEADER:path")` specs (an optional width
  or a `fmt` per column); the table is a thin projection of the same record
  `--jsonl` emits, so `--columns <paths>` / `--print-columns` / `--transpose`
  fall out for free.
- **Detail field tables** (`get` / `summary`, via `_print_detail`) build a
  small `list[console.Column[T]]` by hand: each `Column(label, render)` pairs a
  header with `render(row) -> str` off the typed wire object (`FeedWire`,
  `WatchActionRunWire`, ...). Annotate the list with the wire type so the
  lambdas stay typed.

- `table` prints a labeled header + aligned dashed divider, pads columns to
  the widest cell so headers line up over values, and returns `False` for an
  empty set so the caller prints its own empty-state message.
- Cells are truncated (ellipsis) to `Column.width` (default
  `_DEFAULT_COL_WIDTH`) so one long value can't blow out the line; set a
  per-column `width` to let a column run wider.
- **When a column is the row's pk (`id`), it goes FIRST.** Other identifiers
  (a source's `external_id`) are not the pk and stay where they read best.
- **An absent / empty value renders `console.EMPTY` (`-`)**: the ONE marker,
  shared by table cells (the `--columns` projection: missing path, None, "",
  empty list/dict) AND `get`/`summary` detail fields, so list and detail never
  disagree on "nothing here". Never hand-write `"-"` or a bespoke `"(none)"` /
  `"(no summary)"`; use `console.EMPTY`. `--jsonl` emits the real null, not this.
- Paginated views accumulate the page items into one list, then make a
  single `table` call + the cursor hint.

`config.save()` uses `tempfile.NamedTemporaryFile` so two concurrent CLI processes can't half-overwrite each other's tokens. Permissions are `0600` from the moment the file is created (not chmod'd after).

## Error handling in commands

- **Transport-level errors** (`httpx.HTTPError` subclasses) are transient. In polling loops, warn once and continue; the next iteration may succeed.
- **`AuthError`** (401) means the stored credential is invalid. Tell the user to re-run `magpie auth login`.
- **`ApiError`** (other non-2xx) means the server is reachable but unhappy. Surface the status; don't print the body.
- **`KeyboardInterrupt`** in interactive flows exits 130 (128 + SIGINT), the conventional shell exit code for Ctrl-C. Print a newline first so the message doesn't ride on the terminal's `^C` echo.

All RED/YELLOW `typer.secho` writes go to stderr (`err=True`) so command output stays clean for piping.

## Server-supplied URL safety

The CLI never opens a server-supplied URL blindly. `_safe_authorize_url` requires `scheme in ("http", "https")` and `hostname == configured server hostname` before `webbrowser.open(...)` is allowed to touch it.

## Secrets

A secret (an API key, a token) never comes from argv. It's read from the first line of piped stdin, else the kind's env var when there is one (`$OPENBOWER_API_KEY`, said when it's used; only a kind an account keeps one of has one, since a variable shared by several LLM connections would send one server's key to another), else a hidden prompt (`_read_secret_from` / `_read_secret` in `_shared/secrets.py`). A webhook's URL and headers may also come from its `-f` file, with the rest of its config. `magpie connection create --kind <kind> --url <address>` (an LLM only with `--key`; Slack's address is preset, so it needs no `--url`) and `connection edit --key` take a connection's key that way, and `openbower signal import` / `edit --webhook-url` a signal's webhook URL (its path holds the signal's token); the server checks it with the service before saving it, seals it at rest, and every read shows it as `***`. Piped input has no prompt to confirm, so a piped mutation needs `--yes` (or `--dry-run`): a piped create or edit without it is refused before the key is read or anything is sent, a piped delete after reading what it would delete.

## File-driven config commands

Commands that create / edit server-side resources from operator-authored config (`magpie feed create`, `magpie watch create`, `magpie webhook create`, `magpie openbower signal create`, and their `edit` / `feed source set` siblings; a write whose input is a secret, `openbower signal import` and `edit`'s URL, reads it from stdin or a hidden prompt instead) accept YAML on disk or stdin, plus a no-argument variant that opens `$EDITOR` on a template:

- `magpie watch create -f watch.yaml`
- `magpie watch create -f -` (stdin)
- `magpie watch create` (opens `$EDITOR` on the template via the stdlib editor helper `_open_editor_or_abort` in `_shared/files.py` - NOT `typer.edit`, which typer 0.26 dropped)
- `magpie watch template` emits the skeleton to stdout for piping or redirecting
- a template the server shapes is a `--template` flag on the command, printing what its editor opens (`magpie watch connect-bower <watch_id> --new --template [-o signal.yaml]`: the starting columns from its dry run)

A creating command validates server-side before it mutates: it POSTs once with `?dry_run=true` (server runs the identical serializer/service validation and returns the would-be record without persisting), prints a preview, then prompts to confirm. `--dry-run` stops after the preview; `--yes` skips the prompt and is required when stdin is not a TTY so a pipe can't silently create. Dry-run is a parameter on the real endpoint, not a separate validate route, so the preview's *validation* cannot drift from the create path. It is a validation preview, not a create-success guarantee (persistence can still fail).

YAML round-trips via `yaml.safe_load` into a `dict` and posts straight at the server's JSON endpoint. The server is the single source of validation truth; the CLI's job is to surface DRF's nested 400 error dict (e.g. `{"actions": {"0": {"kind": ["..."]}}}`) as one line per leaf path. New file-driven commands should follow the same modes + template emitter + dry-run/confirm convention.
