# magpie

[![PyPI](https://badgen.net/pypi/v/openmagpie)](https://pypi.org/project/openmagpie/)
[![Python](https://badgen.net/pypi/python/openmagpie)](https://pypi.org/project/openmagpie/)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](https://github.com/obris-dev/openmagpie/blob/main/LICENSE)

The `magpie` CLI, talks to an OpenMagpie server. Every command's options: `magpie <command> --help`.

## Install

```bash
pipx install openmagpie                              # or: uv tool install openmagpie
magpie --server http://<your server's address> auth login
```

The login remembers the server; `magpie version` shows the CLI's and the server's versions, each flagged when a newer release exists. `magpie upgrade` updates the CLI from PyPI (`--check` only reports); it doesn't upgrade the server.

## Sign in

```bash
magpie auth login            # browser device flow
magpie auth status           # who you're signed in as
magpie auth logout           # clear a stored login
```

The CLI keeps its servers and logins in `~/.magpie/config.json`. A device-flow login lasts 14 days from its last use (each command extends it). On a box with no browser (a server you SSH into), `magpie auth login --no-browser` prints the link and code to open on any device. For scheduled jobs that may run less often than every 14 days, sign in with a personal access token: mint one where you're signed in with a browser, then paste it on the box (stdin or a hidden prompt, never the command line; stored in `~/.magpie` at `0600`):

```bash
# where you're signed in:
magpie auth token create --name my-box       # --expires-in-days to set an end; shown once
# then, on the box:
magpie auth login --token                    # paste the printed token at the prompt

magpie auth token list                       # the active ones (never the secret)
magpie auth token revoke <token_id>
```

Minting needs a browser login; a token can't mint another. For CI or an ephemeral box, set `MAGPIE_TOKEN=mgp_...` in the environment instead: it's read on every request, takes precedence over a stored login, and is never persisted, so there's no login step (`auth login` refuses while it's set).

## Feeds

A feed is a set of sources (subreddits, Hacker News, RSS, X, YouTube, Product Hunt) and the items polled from them.

```bash
magpie feed template > feed.yaml             # a starter
magpie feed create -f feed.yaml              # after editing it; or no -f: opens $EDITOR on the template
magpie feed list                             # every feed, with how many watches read each
magpie feed get <feed_id>                    # one feed's definition (config + retention)
magpie feed edit <feed_id>
magpie feed delete <feed_id>                 # refused while a watch reads it

magpie feed source list --feed <feed_id>     # its sources
magpie feed source export --feed <feed_id> > sources.yaml   # in the form set takes
magpie feed source set --feed <feed_id> -f sources.yaml     # replace the list (asks before dropping any)
magpie feed source template                  # the file's shape
magpie feed source get <source_id>
magpie feed source delete <source_id>
magpie feed item list --feed <feed_id>       # the recent items it collected
magpie feed item get <item_id>               # one in full
```

Pause a feed to stop polling it. A resume starts from now; `--from` also collects what it missed, moving every source back to that time in the same step (it asks first: `--yes` skips the prompt, and piped input needs it):

```bash
magpie feed pause <feed_id>
magpie feed resume <feed_id>
magpie feed resume <feed_id> --from 2d       # now / today / yesterday / this-week / 2h / an ISO time / oldest
```

To move a running feed's sources (to collect again, or skip ahead), seek them: `--feed` for every source, or one source by its id. Going back re-fetches from that time (items already stored aren't duplicated); it can't go further back than the feed keeps items. It shows what moves and asks (`--dry-run` previews only, `-y` skips the prompt). A paused feed is refused: resume it with `--from` instead.

```bash
magpie feed source seek --feed <feed_id> --to yesterday
magpie feed source seek <source_id> --to oldest
```

## LLMs

The semantic filter and Extract steps run on the account's LLM connections: any server that speaks OpenAI's API (Ollama, vLLM, LM Studio, OpenAI). Each one has a name, its address (`localhost` for an LLM on the server's own machine), a default model (what a step that names none runs), and a key only when it takes one. The first is the default; a step that names no connection runs on the default, whichever that is when it runs.

```bash
magpie connection create --kind llm --url http://ollama.example.com:11434/v1 --model qwen3:8b --name local
magpie connection create --kind llm --url https://api.openai.com/v1 --model gpt-4.1-mini --name openai --key   # the key from piped stdin or a hidden prompt
magpie connection list --kind llm               # which is the default
magpie llm list                                 # the models a step can run on, each connection's, as last checked
magpie connection check <connection_id>         # ask it now: does it answer, and what it serves
magpie connection edit <connection_id> --default          # make it the default
magpie connection edit <connection_id> --model <model>    # also --name, --reasoning, --no-reasoning, --url, --key
magpie connection delete <connection_id>        # the default can go once another is the default (its steps move with it); one a step names can't, nor the last while steps run on it
magpie watch list --connection <connection_id>  # the watches with a step that runs on it
```

`--reasoning` (`none`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max`) sets how much a thinking model reasons before it answers; `edit --no-reasoning` stops sending it, for a model that takes none. `magpie llm list` is what the web's Model picker offers: one row per model, the default connection first and each connection's default model marked (listed even when the LLM doesn't serve it), with its state when last checked. It reads what each connection last reported, and calls no LLM (one never checked says so). A step runs on the LLM its `connection_id` names (empty: the default) and that LLM's default model unless its `engine.model` names another: set both in `magpie watch action edit <action_id>`, with the ids and models `magpie llm list` shows (or one at a time, `magpie watch action config <action_id> connection_id <connection_id>`, or `null` for the default). A model belongs to its connection: a changed `engine.model` needs its `connection_id` (only an empty model follows the default). When a step's connection or model changes, a model the connection didn't list at its last check is refused (a list it can't trust, none or cut short, refuses nothing). `check` asks the LLM now and keeps what it says, which `llm list` and the picker then show; it exits 1 when the LLM can't be reached or refuses its settings, with the edit that fixes it.

## Slack

A Slack connection is one workspace, through a Slack app's bot token. Make the app once: at https://api.slack.com/apps, Create New App, From a manifest, pick the workspace and paste [`manifest.yaml`](https://github.com/obris-dev/openmagpie/blob/main/apps/core/integrations/slack/manifest.yaml). Install it, then copy its Bot User OAuth Token (`xoxb-`, under OAuth & Permissions). The bot posts in channels it's invited to (`/invite @OpenMagpie`), public or private. It can also post to one person in the app's messages with them, with no invite. An account can connect several workspaces; each is named for its workspace unless you give `--name`.

```bash
magpie connection create --kind slack                 # the bot token from piped stdin or a hidden prompt
magpie connection create --kind slack --name client   # a second workspace, named
magpie connection check <connection_id>               # ask Slack now: does the token work, with the scopes it needs
magpie connection edit <connection_id> --key          # a new token for the same workspace (a reinstalled app)
magpie connection slack channels <connection_id>      # the channels it can see, their ids, and whether the app is in each (--search <text>: by name)
magpie connection slack people <connection_id>        # the workspace's people and their ids, no bots (--search <text>: by any of their names)
magpie connection delete <connection_id>              # disconnect it: the saved token is deleted; refused while a step posts through it
```

## Watches

A watch subscribes to feeds and runs an ordered chain of steps (actions) over each new item: typically a `semantic_filter` (your natural-language criteria) followed by a `webhook`, `bower`, `slack` or `log` delivery. A watch starts from its feeds' newest posts and runs on what they collect from then on. To also run it on posts a feed already has, create it with `is_active: false` and start it with `--occurred-since`:

```bash
magpie watch template > watch.yaml
magpie watch create -f watch.yaml            # after editing it; or no -f: opens $EDITOR on the template
magpie watch list                            # --feed / --webhook / --signal / --connection <its id>: only the ones that use it
magpie watch get <watch_id>
magpie watch edit <watch_id>
magpie watch delete <watch_id>

magpie watch pause <watch_id>
magpie watch start <watch_id>                        # runs on items collected from now on
magpie watch start <watch_id> --occurred-since 2h    # also the feeds' items from the last 2h (up to a day)
```

`start --occurred-since` skips items the watch already ran on, shows how many it would queue and asks (`--yes` skips the prompt, piped input needs it, `--dry-run` shows the count and stops). A running watch refuses it: pause it first, or create it with `is_active: false`.

To run a step over items from further back than a watch start reaches, submit a backfill. It runs the step over the items the previous step passed in a time window, or for the first step, the feeds' items. `--replace` also redoes items already processed, regenerating the chain from that step down, and `--dry-run` shows how many:

```bash
magpie backfill submit --action <action_id> --occurred-since 7d
magpie backfill status <job_id>
magpie backfill list
```

A watch's steps:

```bash
magpie watch action list --watch <watch_id>
magpie watch action template                 # a {kind, config} starter
magpie watch action add --watch <watch_id> -f step.yaml   # --rank to place it (last otherwise); no -f: $EDITOR
magpie watch action get <action_id>
magpie watch action edit <action_id>
magpie watch action delete <action_id>
magpie watch action move <action_id> --rank 0             # its place in the chain, 0 = first
magpie watch action config <action_id>                    # its config
magpie watch action config <action_id> threshold 0.7      # change one value (previewed, then confirmed)
magpie watch action fields <action_id>       # the fields it can send: the post's and earlier steps' outputs
```

`fields` shows what to write in a step's `fields` or `columns` map for each (`--watch <watch_id> --kind <kind>` and `--rank` for a step not added yet); a step that runs after this one is marked, since its outputs are empty when this one sends.

## Send matches somewhere

### To a webhook

Delivery is **instant** (per item) or **digest** (a window of items batched into one emission). A `webhook` action POSTs (or PUTs / PATCHes) one self-describing body; instant and digest use the same shape (instant is a one-item batch):

```json
{
  "watch": {"id": "01K...", "name": "ai-webhook"},
  "action_id": "01K...",
  "delivery": "digest",
  "window": {"since": "...", "until": "..."},
  "items": [
    {
      "key": "reddit_subreddit:abc123",
      "source": {"label": "r/ClaudeAI", "kind": "reddit_subreddit"},
      "item": {"title": "...", "url": "..."}
    }
  ]
}
```

`item` is what the action's `fields` map names, each key filled from the item (`title: title`) or from another step's output (`company: {step: <action_id>, field: company}`); with an empty map, it's all of the feed item. (`include_fields: [title, url]`, the older way to write `fields: {title: title, url: url}`, is refused with that hint.) Another step's output the item doesn't have (its step hasn't run for it, failed, or gave no value) is sent as `null`, and the run's result lists it under `missing` with why. An item field the item doesn't have is left out. `magpie watch action fields <action_id>` lists the fields a step can send (`--watch <watch_id> --kind <kind>` for one not added yet). Each item's `key` is `source:external_id`; delivery is at-least-once, so receivers dedup on it. Every call is recorded with the exact body sent:

```bash
magpie delivery list --action <webhook_action_id>    # the list: state / HTTP / host / items / attempt
magpie delivery get <delivery_id>                    # one call in full, incl. the exact body sent
```

A webhook step signs in to its receiver with its auth: a Bearer token, Basic username and password, or a key in a header the receiver names. The secret is asked for hidden, or piped (never the command line):

```bash
magpie watch action auth <action_id> bearer
magpie watch action auth <action_id> basic --username <username>
magpie watch action auth <action_id> api-key --header X-API-Key
magpie watch action auth <action_id> none                          # clears it
```

Set a webhook up once and test it (Settings | Webhooks in the app does the same):

```bash
magpie webhook create -f webhook.yaml        # `magpie webhook template` for a starter
magpie webhook auth <webhook_id> bearer      # the secret asked for hidden, or piped
magpie webhook test <webhook_id>             # sends a sample; prints the HTTP status
magpie watch action config <action_id> webhook_id <webhook_id>   # a webhook step sends to it (its own url, method, headers and auth are cleared)
```

Saved webhooks read secrets back as `***`, and an edit that leaves one so keeps it. `magpie webhook list` / `get` / `edit` / `delete` manage them; `delete` refuses a webhook a step sends to (`magpie watch list --webhook <webhook_id>` shows which). `magpie watch action test <action_id>` sends a test from a webhook, OpenBower or Slack step as saved (the watch's newest item, or a sample) and prints what came back; it exits 1 without a 2xx, as `webhook test` does.

### To Slack

A `slack` action posts each item to a Slack channel, or to one person, as a card: its title linked to the post, then each of its `fields` (a list of `{label, input}`, at most 10, shown in that order) as `Label: value`, under an optional `message` line. Its `recipient` is where it posts: `{kind: channel, id: <channel id>}` (it starts with C or G) or `{kind: user, id: <person id>}` (it starts with U or W; the post goes to the app's messages with them). A digest posts one message of cards, 15 to a message. It posts through a Slack connection (above), in a channel its app is in, or to a person:

```bash
magpie connection slack channels <connection_id> --search launch   # pick the channel's ID
magpie connection slack people <connection_id> --search ada        # or a person's ID
magpie watch action template > step.yaml     # the slack kind's options
magpie watch action add --watch <watch_id> -f step.yaml
magpie watch action test <action_id>         # posts one test card; says why Slack refused one
```

```yaml
kind: slack
config:
  connection_id: <connection id>
  recipient: {kind: channel, id: <channel id>}
  message: New launch
  fields:
    - {label: Company, input: {step: <extract step id>, field: company}}
    - {label: Points, input: score}
```

To post to a person, make it `recipient: {kind: user, id: <person id>}`. To move a saved step to a person in one command: `magpie watch action config <action_id> recipient '{"kind": "user", "id": "<person id>"}'`.

The step keeps the channel's or the person's name as Slack gives it when the step is saved (the recipient's `name`), and shows it by that.

A Slack connection a step posts through can't be deleted until the step points at another or is removed (`magpie watch list --connection <connection_id>`).

### To OpenBower

A `bower` action delivers each item as a row to an OpenBower custom signal, where its columns can be enriched. One command saves the signal (in Settings | OpenBower, and `magpie openbower signal list`, named `--name` (refused if another signal has it), else the watch's name, numbered when another signal has that; a signal already saved keeps its name) and adds the action sending to it, for a signal you already have or a new one:

```bash
# An existing signal: paste its webhook URL from OpenBower at the hidden prompt; columns are matched to item fields by name
magpie watch connect-bower <watch_id> --webhook-url
# Or piped: there is no prompt to confirm then, so check it first and pass --yes
pbpaste | magpie watch connect-bower <watch_id> --webhook-url --dry-run
pbpaste | magpie watch connect-bower <watch_id> --webhook-url --yes

# A new signal. First connect OpenBower once: its address and an API key (from
# OpenBower's Settings | API keys), checked with OpenBower and saved encrypted. The
# key comes from the piped stdin, its env var, or a hidden prompt, never an argument.
export OPENBOWER_API_KEY=...
magpie connection create --kind openbower --url https://openbower.example.com
# Its name and columns open in $EDITOR, starting with the outputs of the actions
# before it (an Extract's fields), then the post's title and url: rename, remove, add
magpie watch connect-bower <watch_id> --new
# Or start from that file, edit it, and give it with -f (-f - reads it piped)
magpie watch connect-bower <watch_id> --new --template > signal.yaml
magpie watch connect-bower <watch_id> --new -f signal.yaml --yes
# In a script (no terminal), it takes the starting columns as they are
magpie watch connect-bower <watch_id> --new --yes < /dev/null
```

A column's `source` is a post field (`title`) or another action's output (`{step: <action_id>, field: company}`, as `magpie watch action fields` lists them); the server gives each column its type from its source:

```yaml
name: Hiring leads
columns:
  - label: Company
    source: {step: 01ABC..., field: company}
  - label: Role
    source: title
```

`--dry-run` shows the columns it would make, and the post fields you could add (for `--new` on a terminal, after you edit them; `-f`, `--fields` or no terminal skip the editor). `--fields title,url,occurred_at` sends only those post fields (a new signal gets those columns, in that order), `--rank` places the action in the watch's chain (it appends otherwise), and `--action <action_id>` sends one of the watch's OpenBower actions to the signal instead of adding one.

OpenBower skips a cell for a column the signal no longer has; to keep the action tidy after deleting a column there, take its key out of the action's `columns`:

```bash
magpie watch action config <action_id>                                     # the current config, columns map included
magpie watch action config <action_id> columns '{"c_title": "title", "c_url": "url"}'
```

Send a test from the action to see a row land (each test adds one to the signal):

```bash
magpie watch action test <action_id>   # prints the HTTP status and how many rows OpenBower took
```

The webhook URL is kept on the saved signal, not the step. After rotating it in OpenBower, give the signal the new one:

```bash
magpie openbower signal edit <signal_id> --webhook-url                  # asks for it hidden
pbpaste | magpie openbower signal edit <signal_id> --webhook-url --yes   # or piped
```

The account's OpenBower connection (one per account): `magpie connection list` / `get`, `magpie connection edit <connection_id>` (asks for the address and key, Enter keeping each; `--url` / `--key` change either), `magpie connection check <connection_id>` (asks OpenBower whether it still works), `magpie connection delete <connection_id>`. The key is read from piped stdin, `$OPENBOWER_API_KEY` or a hidden prompt, never the command line, and every read shows it as `***`.

Saved signals:

```bash
magpie openbower signal list
magpie openbower signal template > signal.yaml            # a name and columns (text, number, url, datetime or date)
magpie openbower signal create -f signal.yaml             # makes it in OpenBower with the connection; no -f: $EDITOR
magpie openbower signal import --name "Hiring leads"      # an existing one, by its webhook URL (piped or hidden); no connection needed
magpie openbower signal get <signal_id>                   # its columns, each with the key a step's columns map names
magpie openbower signal edit <signal_id>                  # a new name, or the rotated URL (--name, --webhook-url)
magpie openbower signal refresh <signal_id>               # read its columns again
magpie openbower signal delete <signal_id>                # leaves it in OpenBower; refused while a step sends to it
```

## See what it found

Each step's runs, scoped by `--action`; this works for every kind (a filter's score and reason show for `semantic_filter`):

```bash
magpie activity summary --action <action_id>          # runs per state over a window
magpie activity list --action <action_id>             # the run log (--state, --after)
magpie activity get <run_id>                          # one run in full
magpie activity export --action <action_id> -o runs.csv   # to a file: CSV, or NDJSON with --jsonl; an extract step's fields become columns
```

`export` covers the last 7 days by completion unless you give a window (`--occurred-since` / `--completed-since` and their `-until`); `--print-columns` lists the columns.

Observability views (`activity`, `delivery`) render a human table. On a terminal it is **prompt-paged**: each page prints under a `Page: <n>` marker, then `Fetch next page? [Y/n]` (Enter advances) until you decline or run out, with earlier pages in your terminal's scrollback. Piped or redirected, it prints one page plus a `Next page: --after <cursor>` hint. `--jsonl` emits newline-delimited JSON (one object per row) for `jq` / piping, also prompt-paged at a terminal, one page when piped. It pairs with `-o <file>` to dump a page to the file while the next cursor prints to stdout (an opaque value to pass back as-is, empty when done), so a script loops on the cursor and passes `--after`:

```bash
next=""
i=0
while next=$(magpie activity list --action ID --jsonl --after "$next" -o "page_$i.jsonl"); [ -n "$next" ]; do
  i=$((i + 1))
done
```

## Telemetry

```bash
magpie telemetry status                      # this server's anonymous-telemetry mode
magpie telemetry disable                     # or enable
```
