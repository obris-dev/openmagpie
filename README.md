<p align="center">
  <img src="assets/magpie-logo-on-transparent.png" alt="OpenMagpie" width="220">
</p>

<p align="center">
  Open-source social listening
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-blue.svg" alt="License"></a>
</p>

<p align="center">
  <b><a href="https://www.openmagpie.ai/">openmagpie.ai</a></b> |
  <a href="#install">Install</a> |
  <a href="apps/cli/README.md">CLI reference</a> |
  <a href="CHANGELOG.md">Changelog</a>
</p>

---

<p align="center">
  <img src="assets/cli-tour.gif" alt="magpie CLI tour: the feed's sources, the watch's semantic filter, then the matches with scores and links" width="900">
</p>

## What it does

You scan social platforms and community sites (X/Twitter, YouTube, Reddit, Hacker News, RSS feeds, and more) looking for someone talking about your product, hitting a problem it solves, or asking a question you can answer well. Getting there while the conversation is happening is how you build a brand and a community around what you know: a mention answered the day it's posted beats one found in next month's report. OpenMagpie watches the threads for you so you spend your time on engagement instead of searching.

You curate sources into a feed, write a natural-language description of what's relevant (for example, "someone frustrated with manual social monitoring and asking for alternatives"), and a local LLM run via any OpenAI-compatible runner (e.g. Ollama, vLLM, LM Studio) scores each new post against it. Matches go to a webhook, an [OpenBower](https://github.com/obris-dev/openbower) signal, or your logs (more integrations coming); everything else is dropped. You read the hits instead of the firehose.

## Where it listens

OpenMagpie listens wherever communities are having those conversations.

- **Public discussion (today):** X/Twitter, YouTube, Reddit, Hacker News, and any RSS or Atom feed (news, blogs, Substack publications, and forums that publish feeds).
- **Product launches (today):** Product Hunt, through its official API with your own developer token.
- **Communities you're in (roadmap):** Slack workspaces and LinkedIn you already belong to, so you catch relevant threads in the groups where you participate, no admin or app install required.
- **Public discussion (soon to be added):** Facebook, TikTok, and Instagram.

## Install

One command on the machine that will run it: a Linux server, or Docker Desktop on a Mac or Windows (needs Docker with Compose v2, on amd64 or arm64):

```bash
curl -fsSL https://openmagpie.ai | sh
```

It makes an `openmagpie-server` folder in your home directory, writes its settings (with secrets of its own), asks where your LLM is, pulls the published images for the newest release and starts them. Then open the address it prints, `http://<this machine's address>`, from any browser that can reach the machine, and create your account. The first visitor to a fresh install lands on sign-up.

Prefer not to pipe a script into `sh`? Read it first, then run it:

```bash
curl -fsSLO https://openmagpie.ai/install.sh
less install.sh
sh install.sh
```

It installs the newest release; to pick one from [the releases](https://github.com/obris-dev/openmagpie/releases), run `OPENMAGPIE_VERSION=vX.Y.Z sh install.sh`.

Or clone a release and run its installer, naming the release you cloned (it downloads that release's install files and images):

```bash
git clone --depth 1 --branch vX.Y.Z https://github.com/obris-dev/openmagpie.git
OPENMAGPIE_VERSION=vX.Y.Z sh openmagpie/scripts/install.sh
```

It serves plain HTTP on port 80; `magpie-admin set OPENMAGPIE_ADDRESS=magpie.example.com` (a domain pointed at the machine) serves HTTPS with a certificate it gets itself. `magpie-admin` runs it from there: `status`, `start`, `stop`, `logs`, `set` for settings, `upgrade`, `backup`. The CLI talks to the same address: `pipx install openmagpie`, then `magpie --server http://<address> auth login`. [DEPLOY.md](DEPLOY.md) covers the services, every setting, backups, upgrades and moving an older install in.

### Upgrading

```bash
magpie-admin upgrade          # the newest release, or one you name: magpie-admin upgrade vX.Y.Z
```

It fetches that release's install files, backs up the database, pulls its images and restarts; migrations run before anything else starts, and your data and `.env` stay. By hand, in the install's folder (`files.txt` lists each file a release ships: its place in the repo, then in the install):

```bash
v=vX.Y.Z    # the release to move to: one from https://github.com/obris-dev/openmagpie/releases
raw="https://raw.githubusercontent.com/obris-dev/openmagpie/$v"
curl -fsSL -o files.txt "$raw/selfhost/files.txt"
grep -v '^#' files.txt | while read -r from to; do
  [ -n "$to" ] && mkdir -p "$(dirname "$to")" && curl -fsSL -o "$to" "$raw/$from"
done
# set OPENMAGPIE_VERSION=$v in .env, then:
magpie-admin start
```

## Develop it (the quickstart)

To work on OpenMagpie itself, run the quickstart from a clone: the dev stack (built from source, hot reload, reached at `localhost`) with an example account, feed and watch (needs Docker and uv):

```bash
git clone https://github.com/obris-dev/openmagpie.git
cd openmagpie
./scripts/quickstart/run.sh
```

Once setup finishes, keep processing new posts in the background:

```bash
make up-jobs        # run the schedulers in the background
tail -f .jobs/*.log # watch them work
```

<img src="assets/quickstart.gif" alt="The quickstart from a clone to first matches: prerequisites check, LLM setup prompts, personalizing the listener (which subreddits, what to flag, how strict), then the seeded backlog scoring and the ready summary" width="900">

Prefer to not generate seed data? `SKIP_DATA_SEED=1 ./scripts/quickstart/run.sh` brings up the stack without sample data.

It walks you through your first listener (which subreddits to watch, what to flag in plain language, how strict), seeds it, and once an LLM is reachable runs the pipeline once so the first matches print straight to the logs, tagged `[quickstart]`. Matches show up in the terminal, the web app's Activity page (`http://localhost:3001`) and the CLI activity log. Your feed and watch are saved as editable YAML in `config/quickstart/` (see [config/README.md](config/README.md) for editing and reusing them). Want more posts to start with? `DAYS=7 ./scripts/quickstart/seed.sh` backfills a week instead of a day. See [examples/README.md](examples/README.md) for ready-made starters to apply by hand. Or have an AI assistant interview you and build the config: copy the prompt in [Set it up with an AI assistant](examples/README.md#set-it-up-with-an-ai-assistant).

### Prereq: an OpenAI-compatible LLM endpoint

OpenMagpie is BYO LLM; the dev stack doesn't bundle one. Whatever you already run almost certainly works, because **Ollama, vLLM, llama.cpp, and LM Studio all expose an OpenAI-compatible `/v1` API** (so do hosted providers like OpenAI, Together, or Groq). OpenMagpie talks to that `/v1` endpoint with the standard OpenAI client, so you just point `ENGINE_BASE_URL` at it. The quickstart validates your endpoint and points you at the model of your choice.

- **Local.** Any OpenAI-compatible server on your machine works; point `ENGINE_BASE_URL` at its `/v1`: Ollama (`http://host.docker.internal:11434/v1`), vLLM (`:8000/v1`), LM Studio (`:1234/v1`), or llama.cpp (`:8080/v1`). The shipped default is Ollama's `:11434`. New here and want the quickest start? Install [Ollama](https://ollama.com/download), then `ollama pull qwen2.5:7b && ollama serve`.
- **Remote (LAN box, GPU server, cloud).** Set `ENGINE_BASE_URL=http://your-host:11434/v1` in `apps/core/.env`.
- **Hosted API.** Set `ENGINE_BASE_URL=https://api.openai.com/v1` and `ENGINE_API_KEY=...` (local servers leave the key blank).

Set `ENGINE_MODEL` to the model you want to judge with. A 7B model judges in roughly 1 to 3 seconds on Apple Silicon or a recent NVIDIA GPU; CPU-only works but is slower.

### Use it

The quickstart already built and seeded everything and put the `magpie` CLI on your `PATH`. Drive it from there:

```bash
magpie auth login                            # browser device flow
magpie feed create                           # opens $EDITOR on a feed template (sources + retention)
magpie watch create                          # opens $EDITOR on a watch template (feeds + action chain)
magpie activity summary --action <action_id> # per-state run breakdown for any action (filter, webhook, log)
```

On a headless box (a server you SSH into, no browser), skip the device flow and use a personal access token. Mint one where you're signed in with a browser, then sign in with it on the box; the token is pasted (stdin or a hidden prompt, never the command line) and stored in `~/.magpie` at `0600`, persisting across sessions:

```bash
# where you're signed in:
magpie auth token create --name my-box
# then, on the box:
magpie auth login --token   # paste the printed token at the prompt
```

For CI or an ephemeral box, set `MAGPIE_TOKEN=mgp_...` in the environment instead: it's
read on every request, takes precedence over a stored login, and is never persisted (the
`GH_TOKEN` pattern), so no login step. Manage tokens with `magpie auth token list` /
`create` / `revoke` (minting needs a browser login; a token can't mint another).

A watch's `actions:` chain typically starts with a `semantic_filter` (your natural-language criteria + threshold) followed by a `webhook` or `log` delivery. Pick a backfill window when you create the feed, create the watch before the feed polls, and the first `make local-tick` scores real posts against your criteria immediately, with no wait for the scheduler. A watch starts from its feed's newest item; to score posts the feed collected before the watch existed, run `magpie backfill submit --action <action-id> --occurred-since 7d`.

Full command list: the [magpie CLI reference](apps/cli/README.md). The dev loop runs through `make`: see [make/README.md](make/README.md) or `make help`.

### Running it continuously

`make local-tick` runs one pass by hand. For ongoing operation, start the background scheduler. The four pipeline stages each tick on their own cadence (poll feeds, trigger watches, drain runs, flush digests), a job every minute deletes the items of deleted feeds (`clean_deleted_feeds`), and daily sweeps delete expired sign-in tokens and stored secrets nothing uses any more (`clean_orphaned_secrets`):

```bash
make up-jobs                  # start the tickers (a pid + log per stage under .jobs/)
tail -f .jobs/drain.log       # watch a stage
make down-jobs                # stop them
```

Each stage is single-flight: a pass that outruns its interval self-skips the next tick, so loops never stack. Production scheduling is then just a plain cron entry per command on the same cadences, with no flock or singleton infrastructure. Override any cadence inline, e.g. `make up-jobs DRAIN_INTERVAL=30`.

Run `make help` for the full target list (`make up` / `down`, `make logs`, `make local-test`, `make local-check`, and so on).

### Upgrading a checkout

A quickstart checkout upgrades in place from its directory (an install upgrades with [`magpie-admin upgrade`](#upgrading)):

```bash
make upgrade                  # or: ./scripts/upgrade.sh
```

It stops any in-flight job pass, advances the checkout to the latest release tag, rebuilds the stack, applies migrations, and refreshes the `magpie` CLI. If an upgrade stops partway (for example a release that needs a new setting in `apps/core/.env`), run `make upgrade` again: it adds what's missing and finishes the job. If you run the background tickers (`make up-jobs`), run `make down-jobs` first and `make up-jobs` after: a ticker can otherwise start a pass into the old container mid-rebuild, and that pass is killed with it. **Your data is preserved** (the database volume persists, migrations are additive, and it never re-seeds). For the bleeding edge instead of a release, `OPENMAGPIE_BRANCH=main make upgrade`.

A quickstart checkout used as a server (before 0.20.0 that was the only install) moves to the self-hosted install with `magpie-admin import`, and `make upgrade` offers it once the checkout is on a release that has one (run it again after the upgrade that gets it there). It installs alongside, then copies the checkout's database, encryption key, LLM and settings in, and asks you to change the quickstart's example password if it's still set. The checkout is stopped, not changed: `make up` and `make up-jobs` in it bring it back. [DEPLOY.md](DEPLOY.md#moving-a-git-install-in) has the details.

### If your encryption key leaks

Connections and saved webhooks are stored encrypted under `SECRETS_ENCRYPTION_KEY` in `apps/core/.env`, which the quickstart creates. If that file was exposed, change the key:

```bash
make rotate-secrets-key       # makes a new key, re-encrypts what's stored, updates apps/core/.env
```

Core is stopped while it runs; if it's interrupted, run it again to finish (core won't start until you do). On a self-hosted install it's `magpie-admin rotate-key` (see [Changing the encryption key](DEPLOY.md#changing-the-encryption-key)). A new key doesn't undo a leak of your database along with the old key: in that case, also replace the credentials themselves where they were issued.

## How it works

A `Feed` is a reusable, curated stream (a set of sources plus an item log). A `Watch` subscribes to one or more feeds and runs an ordered **action chain** over each new item: a `semantic_filter` gates the chain (a score below threshold stops it), and downstream `webhook` / `bower` / `log` actions deliver what passes. One feed can back many watches, so you pay for source polling once.

```mermaid
flowchart TD
    SOURCES["Sources<br/>X/Twitter, YouTube, Reddit,<br/>Hacker News, RSS/Atom, Product Hunt"]
    FEED["Feed<br/>curated sources + item log"]
    WATCH["Watch<br/>subscribes to one or more feeds"]
    FILTER["semantic_filter<br/>scores each item against your description"]
    LLM["Your LLM<br/>any OpenAI-compatible /v1 API<br/>Ollama, vLLM, llama.cpp, LM Studio, OpenAI"]
    DELIVER["webhook / log<br/>instant or digest"]
    DROPPED["dropped"]

    SOURCES -- "poll" --> FEED
    FEED -- "new items" --> WATCH
    WATCH -- "action chain" --> FILTER
    FILTER -. "judged by" .-> LLM
    FILTER -- "at or above threshold" --> DELIVER
    FILTER -- "below threshold" --> DROPPED
```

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

`item` is what the action's `fields` map names, each key filled from the item (`title: title`) or from another step's output (`company: {step: <extract step id>, field: company}`); with an empty map, it's all of the feed item. (`include_fields: [title, url]`, the older way to write `fields: {title: title, url: url}`, is refused with that hint.) Another step's output the item doesn't have (its step hasn't run for it, failed, or gave no value) is sent as `null`, and the run's result lists it under `missing` with why. An item field the item doesn't have is left out. `magpie watch action fields <id>` lists the fields a step can send (`--watch <id> --kind <kind>` for one not added yet). Each item's `key` is `source:external_id`; delivery is at-least-once, so receivers dedup on it. Every call is recorded as a `WatchActionDelivery` you can inspect:

```bash
magpie delivery list --action <webhook_action_id>    # the list: state / HTTP / host / items / attempt
magpie delivery get <delivery_id>                    # one call in full, incl. the exact body sent
```

### Send matches to OpenBower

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

The action keeps only the signal's webhook URL. After rotating it in OpenBower, give the action the new one, with `--secret` so it never lands in your shell history:

```bash
magpie watch action config <action_id> url --secret                 # asks for it hidden
pbpaste | magpie watch action config <action_id> url --secret --yes   # or piped
```

A webhook signs in to its receiver with its auth: a Bearer token, Basic username and password, or a key in a header the receiver names. The secret is asked for hidden, or piped:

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
```

See [AGENTS.md](AGENTS.md) for the design conventions (char pointers, typed-blob pattern, the trigger/drain/flush execution model).

## Why self-host it

Social listening is a crowded market (Brand24, Mention, Octolens, Syften, and tools like OutX that pair monitoring with AI-drafted replies). They are all closed SaaS behind a paid plan, a trial, or a sales demo, and the few genuinely free options are basic mention notifiers, not full listening. OpenMagpie is the open, self-hostable exception: run it on your own box with your own model for the cost of the hardware.

- **Open source.** Apache 2.0, the whole stack. Read it, fork it, and extend the connectors and engines yourself.
- **Bring your own LLM.** Relevance is judged by an LLM you run (via any OpenAI-compatible backend like Ollama, vLLM, llama.cpp, LM Studio etc), so your criteria and your matches stay on your infrastructure when you self-host the model.
- **Natural-language matching.** You describe what's relevant in natural language and the model scores each new post on meaning.
- **Auditable.** Every poll, judgement, and delivery is a row you can inspect (`magpie activity summary` / `delivery list`), as a table or `--jsonl` to pipe into `jq` / an LLM, or written to a file with `-o`.

## What's shipped today

| Layer | Shipped |
|---|---|
| Connectors | Reddit, Hacker News, RSS/Atom, X/Twitter, YouTube, Product Hunt ([below](#connectors)) |
| Engines | Any OpenAI-compatible `/v1` API: Ollama, vLLM, llama.cpp, LM Studio, OpenAI, ... |
| Interfaces | the web app, the `magpie` CLI, the REST API (`/v1`) |
| Action kinds | `semantic_filter` (LLM-judged), `extract` (LLM-pulled fields), `webhook`, `bower` (OpenBower), `log` |
| Delivery modes | instant, digest |
| Webhook methods | `POST`, `PUT`, `PATCH` |
| Delivery audit | per-attempt `WatchActionDelivery` |

### Connectors

| Connector | Source kind | Needs |
|---|---|---|
| Reddit | `reddit_subreddit` | nothing |
| Hacker News | `hn_feed`, `hn_comment` | nothing |
| RSS/Atom | `rss` | nothing |
| X/Twitter | `twitter_search` | an x.com session cookie |
| YouTube | `youtube_search` | nothing (a session cookie only for age-restricted videos) |
| Product Hunt | `producthunt_launches` | your developer token (`PRODUCT_HUNT_TOKEN` in `apps/core/.env`) |

X/Twitter and YouTube ride an unofficial route; [apps/core/credentials/README.md](apps/core/credentials/README.md) covers the cookie setup and the terms-of-service caveat. Product Hunt is read through its official API; please read Product Hunt's API terms of service and use the connector within them. Per-release history is in the [changelog](CHANGELOG.md).

## Roadmap

- **More connectors**: Facebook, TikTok, and Instagram (soon to be added), then Slack, LinkedIn, GitHub, Bluesky, and Mastodon.
- **More engines**: Anthropic and a keyword engine behind the same `Engine` Protocol.
- **Learns from feedback**: thumbs up/down on past matches become few-shot examples for the next pass.
- **Run-history in the payload**: the upstream filter score and chain provenance as an opt-in webhook field.
- **Branching and parallel chains**: the data model already carries `WatchPath` and dense action ranks; multi-path and DAG branching are post-v1.
- **Retention**: pruning for `WatchActionRun` and `WatchActionDelivery` history.

## Project structure

uv workspace; one root `uv.lock` for everything Python.

```
apps/
  core/                       Django backend (deployable)
    common/                   BaseModel (ULID PK + timestamps), ULIDField, locks + lease renewer, db ceilings, /healthz
    accounts/                 User / Account / UserProfile + services + AccountScopedAPIView mixin
    auth_api/                 signup / login / logout / me + tokens/* + device-flow handshake (DRF)
    sources/                  Connectors (listed under Connectors above) + SourcePayload classes + registry
    feeds/                    Feed + Source + FeedItem + FeedCleanup models + poll orchestrator + item log
    engine/                   Engine Protocol + OpenAICompatEngine + registry (+ probe)
    watches/                  Watch + WatchFeed + WatchPath + WatchAction + WatchActionRun + WatchActionDelivery
    webhooks/                 saved webhooks (one URL and its auth, used by many steps)
    integrations/             outside services (openbower/: connections and saved signals)
    vault/                    encrypted secrets (SECRETS_ENCRYPTION_KEY)
    telemetry/                anonymous usage telemetry (TELEMETRY.md)
    conf/                     settings (base/local), urls, wsgi
  cli/                        magpie CLI (Typer + httpx + Pydantic); distributed as a standalone wheel
packages/
  openmagpie-schema/          Pure Pydantic models shared by core + cli (configs, wire types, feed shapes)
web/                          pnpm workspace: apps/{app,marketing,blog,email-render} (Next.js) + packages/{ui,api-utils,auth,schema,tailwind-config,eslint-config}
selfhost/                     the self-hosted install's files (files.txt lists them) + its tests; DEPLOY.md documents it
make/                         Per-concern Makefile targets
scripts/                      install.sh (the one-line install), the quickstart (quickstart/), upgrade.sh, ci/ (path rules for CI) + dev tooling
tools/                        Python dev tooling (schema_sync/: the shared schema.json)
```

## Documentation

- [DEPLOY.md](DEPLOY.md): the self-hosted install: its services, `magpie-admin`, every setting, backups and upgrades.
- [CONTRIBUTING.md](CONTRIBUTING.md): contribution flow, branch naming, running the checks.
- [CHANGELOG.md](CHANGELOG.md): notable changes per release.
- [magpie CLI reference](apps/cli/README.md): install + the full command list.
- [make/README.md](make/README.md): the important dev `make` commands (`make help` for the full list).
- [AGENTS.md](AGENTS.md): cross-cutting design conventions, plus per-area notes: [apps/core](apps/core/AGENTS.md), [apps/cli](apps/cli/AGENTS.md), [web](web/AGENTS.md).

## Telemetry

OpenMagpie sends **anonymous** usage telemetry, **on by default** and easy to turn off. It helps prioritize what to build (which sources next? is setup too hard?) without ever sending your content. Turn it off with `magpie telemetry disable`, or `DO_NOT_TRACK=1` (`magpie-admin set DO_NOT_TRACK=1` on an install). Exactly what is and isn't collected: [apps/core/TELEMETRY.md](apps/core/TELEMETRY.md).

## License

OpenMagpie is open source under the [Apache License 2.0](LICENSE), with optional enterprise directories (`**/ee/`) reserved for future commercial features.
