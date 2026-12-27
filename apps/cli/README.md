# magpie

The `magpie` CLI, talks to an OpenMagpie server.

## Install (editable, for dev)

```bash
uv sync                # creates .venv with deps from uv.lock
uv run magpie --help
```

To put `magpie` on your global `PATH`:

```bash
uv tool install --editable .
```

## Quickstart

```bash
magpie auth login            # browser device flow (headless? see auth in Commands)
magpie feed create           # opens $EDITOR on a feed template (sources + retention)
magpie watch create          # opens $EDITOR on a watch template (feeds + action chain)
```

Create a feed of sources to watch, then a watch that subscribes to it and runs an action chain over each new item, typically a `semantic_filter` (your plain-English criteria) followed by a `webhook` or `log` delivery. Pick a backfill window when you create the feed and the first `make local-tick` scores real posts against your criteria immediately.

## Commands

| Command | What it does |
|---|---|
| `magpie auth login` / `logout` / `status` | Device-flow sign-in. `--token` for a headless personal-access-token login (token read from piped stdin or a hidden prompt, never argv; persisted to `~/.magpie`). Or set `MAGPIE_TOKEN` in the environment as an ambient credential, read on every request, precedence over a stored login, never persisted (CI / ephemeral, no login step; `login` refuses while it's set). `status` shows identity; `logout` clears a stored login. A device-flow login lasts 14 days from its last use (each command extends it); for scheduled jobs that may run less often, use a personal access token (`--token`) |
| `magpie auth token create` / `list` / `revoke` | Personal access tokens for headless login: `create --name [--expires-in-days]` mints one (shown once), `list` the active ones (secret never shown), `revoke <id>` ends one. Minting needs a browser login; a token can't mint another |
| `magpie feed create` / `list` / `get` / `edit` / `delete` | Curated source streams: `get` shows one feed's definition (config + retention), `list` all feeds; both show how many watches read each. `delete` refuses a feed watches read, naming the newest few and pointing at `watch list --feed <id>` |
| `magpie feed source list` / `set` / `export` / `delete` / `get` / `template` | A feed's source set: `list` / `set` / `export` take `--feed <id>`; `delete` / `get` take the source's own id (the feed is resolved + confirmed for you); `template` emits a skeleton |
| `magpie feed source seek` | Move the polling watermark: `seek <source_id>` for one source, `seek --feed <id>` for every source on a feed, to a required `--to` (`oldest` = as far back as the feed's retention allows / `now` / `today` / `yesterday` / `this-week` / `2h` = two hours ago / an ISO datetime). Forward: the next poll starts at the target (a poll already running may record the skipped window once). Backward: the next poll re-fetches from the target; stored items aren't duplicated, unseen ones arrive as new. The target can't be older than the feed's retention window. A paused feed is refused: resume it with `resume --from`. Previews the per-direction tally, then confirms (`--dry-run` to preview only, `-y` to skip the prompt) |
| `magpie feed pause` / `resume` | Stop polling a feed, or resume a paused one from now; `resume --from 2d` also moves every source back to that time in the same step, so the next poll collects the posts since then; on a running feed it just moves them (it asks first: `--yes` skips the prompt, piped input needs it) |
| `magpie feed item list` / `get` | A feed's items (read-only, server-produced): `list --feed <id>` the recent item stream, `get <item_id>` one item in full. No create / edit / delete |
| `magpie watch create` / `list` / `get` / `edit` / `delete` | Watches over feeds (subscriptions + action chain); `list --feed <id>` only the watches that read that feed, `list --webhook <id>` / `--signal <id>` only the ones with a step that sends to that saved webhook / OpenBower signal |
| `magpie watch pause` / `start` | Stop running a watch, or start a paused one on items collected from then on; `start --occurred-since 2h` also runs it over its feeds' items published in the last 2h (up to a day), skipping any it already ran on, after showing how many it would queue and asking (`--yes` skips the prompt; piped input needs it; `--dry-run` shows the count and stops). A running watch refuses it: pause it, or create it with `is_active: false` |
| `magpie watch action list` / `get` / `add` / `edit` / `delete` / `template` | A watch's action chain: `list` / `add` take `--watch <id>`; `get` / `edit` / `delete` take the action's own id. `add` / `edit` take a `{kind, config}` file (`-f`, or omit for `$EDITOR`), `add --rank` places it (if not given, it goes last); `template` emits a starter |
| `magpie watch action config` | `config <id>` shows an action's config; `config <id> <key> <value>` changes one value in it, through the same preview and confirm as `edit` |
| `magpie watch action fields` | `fields <id>` lists the fields an action can send: the post's, and other actions' outputs, each with what to write in its `fields` or `columns` map (WRITE AS). `--watch <id> --kind <kind>` (and `--rank`) for an action not added yet. An action that runs after it is marked (its outputs are empty when this one sends); in `--jsonl`, `source` is `post` or `action` |
| `magpie watch connect-bower` | Sends a watch's posts to an OpenBower signal, saved in Settings (`--name`, or the watch's name): an existing one by its webhook URL (`--webhook-url`, piped or typed hidden, never argv) or a new one made with the account's connection (`--new`). A new one's name and columns open in `$EDITOR` on a terminal, starting with the outputs of the actions before it, then the post's title and url, with up to 10 more fields to uncomment; `--template` prints that file (`-o` to write it), `-f` gives it back (`-f -` piped), `--fields` picks post fields. Adds an action (`--rank`), or sends one of the watch's (`--action`) to the signal |
| `magpie webhook create` / `list` / `get` / `edit` / `delete` / `template` | Saved webhooks: set up once (name, URL, method, headers). Secrets read back as `***`; an edit that leaves one so keeps it. `delete` refuses a webhook a step sends to, naming the newest few and pointing at `watch list --webhook <id>` |
| `magpie webhook auth` / `test` | `auth <id> bearer\|basic\|api-key\|none` sets how it signs in, the secret piped or typed hidden (never argv); `test <id>` sends a sample delivery and prints what came back (exits 1 without a 2xx) |
| `magpie watch action auth` | The same as `webhook auth`, for a webhook step with its own URL |
| `magpie watch action test` | `test <id>` sends a test from a webhook or OpenBower step, as saved (the watch's newest item, or a sample when it has none, through its fields or columns; an OpenBower test adds a row each time), and prints what came back: the status, the rows OpenBower took, or why it was refused (exits 1 without a 2xx) |
| `magpie connection create` / `list` / `get` / `edit` / `delete` / `check` | What the account keeps to work with another service, one of each kind (OpenBower: its address and an API key). `create --kind openbower --url <address>`; the key is read from piped stdin, `$OPENBOWER_API_KEY` (said when used) or a hidden prompt, never argv, and checked with OpenBower before it's saved; every read shows it as `***`. `edit <id>` asks for the address and key (hidden), Enter keeping each, or `--url <address>` / `--key` changes either (another server needs the key again); `check <id>` asks OpenBower whether it still works. `watch connect-bower --new` creates a signal with it |
| `magpie openbower signal template` / `create` / `import` / `list` / `get` / `edit` / `refresh` / `delete` | Saved OpenBower signals. `create -f signal.yaml` (`-` for stdin; no `-f` opens `signal template`'s starter in `$EDITOR`) makes one in OpenBower from its name and columns (each a label and a type: text, number, url, datetime or date) with the account's connection, and saves it. `import` saves an existing one by its webhook URL (from the signal's Webhook tab in OpenBower), read from piped stdin or a hidden prompt, never argv, then asks for its name (`--name` gives it; piped input needs it); no connection is needed, and its columns are read from OpenBower. Every read shows the URL masked and OpenBower's id for it as `external_id`; `get`, `refresh`, and the import and edit previews show each column's key, what a step's `columns` map names (a create's preview has none yet: OpenBower makes them). `edit <id>` asks for a new URL (hidden) and name, Enter keeping each, and sends only what changed; `--name <new>` and `--webhook-url` (the rotated URL OpenBower shows for the same signal, piped or typed) skip the asking. `refresh <id>` reads its columns again; `delete` leaves it in OpenBower, and refuses a signal a step sends to, naming the newest few and pointing at `watch list --signal <id>`. A watch's OpenBower step sends to one by `signal_id` (`watch action template`), and `watch action get` names it |
| `magpie activity summary` / `list` / `get` | One action's run audit, scoped by `--action <id>`: `summary` is a per-state breakdown over a window, `list` the individual run log (`--state` / `--after`), `get <run_id>` one run in full. Works for every action kind (filter, webhook, log); item title + feed name come from the response join, with the filter score + reason shown only for `semantic_filter` actions |
| `magpie delivery list` / `get` | Outbound webhook delivery audit: `list --action <id>` the attempts (state / HTTP / host / items / attempt), `get <delivery_id>` one call in full incl. the exact body sent |
| `magpie feed template` / `watch template` | Emit a config skeleton to stdout |
| `magpie backfill submit` / `status` / `list` | Re-run an action over the previous step's passes: `submit --action <id>` + a required time window (`--replace` regenerates the whole chain from that action down; `--dry-run` previews the size), `status <job_id>` a queued job's progress, `list` past jobs |
| `magpie version` | Show the CLI + connected-server versions, each flagged when a newer release exists on its own track |
| `magpie upgrade` | Self-update the CLI to the latest release on PyPI (`--check` to only report; `--yes` off a TTY). Upgrades the CLI, not the server |
| `magpie telemetry status` / `enable` / `disable` | Read or set this instance's anonymous-telemetry mode |

Observability views (`activity`, `delivery`) render a human table. On a terminal it is **prompt-paged**: each page prints under a `Page: <n>` marker, then `Fetch next page? [Y/n]` (Enter advances) until you decline or run out, with earlier pages in your terminal's scrollback. Piped or redirected, it prints one page plus a `Next page: --after <cursor>` hint. `--jsonl` emits newline-delimited JSON (one object per row) for `jq` / piping — also prompt-paged at a terminal, one page when piped. It pairs with `-o <file>` to dump a page to the file while the next cursor prints to stdout (an opaque value to pass back as-is, empty when done) — so a script loops on the cursor and passes `--after`:

```bash
next=""
i=0
while next=$(magpie activity list --action ID --jsonl --after "$next" -o "page_$i.jsonl"); [ -n "$next" ]; do
  i=$((i + 1))
done
```

Planned: `--follow` to tail new rows live.

Config lives at `~/.magpie/config.json`.
