# Contributing to OpenMagpie

Thanks for helping out. This page covers setting up the dev stack, the
contribution flow, the branch naming convention, and how to run the checks
locally so your PR is green the first time.

## Development setup

Run the quickstart from a clone: the dev stack (built from source, hot reload, reached at `localhost`) with an example account, feed and watch (needs Docker and uv):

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


### An LLM endpoint

OpenMagpie is BYO LLM; the dev stack doesn't bundle one. Whatever you already run almost certainly works, because **Ollama, vLLM, llama.cpp, and LM Studio all expose an OpenAI-compatible `/v1` API** (so do hosted providers like OpenAI, Together, or Groq). OpenMagpie talks to that `/v1` endpoint with the standard OpenAI client, so you just point `ENGINE_BASE_URL` at it. The quickstart validates your endpoint and points you at the model of your choice.

- **Local.** Any OpenAI-compatible server on your machine works; point `ENGINE_BASE_URL` at its `/v1`: Ollama (`http://host.docker.internal:11434/v1`), vLLM (`:8000/v1`), LM Studio (`:1234/v1`), or llama.cpp (`:8080/v1`). The shipped default is Ollama's `:11434`. New here and want the quickest start? Install [Ollama](https://ollama.com/download), then `ollama pull qwen2.5:7b && ollama serve`.
- **Remote (LAN box, GPU server, cloud).** Set `ENGINE_BASE_URL=http://your-host:11434/v1` in `apps/core/.env`.
- **Hosted API.** Set `ENGINE_BASE_URL=https://api.openai.com/v1` and `ENGINE_API_KEY=...` (local servers leave the key blank).

Set `ENGINE_MODEL` to the model you want to judge with. A 7B model judges in roughly 1 to 3 seconds on Apple Silicon or a recent NVIDIA GPU; CPU-only works but is slower.


### Running it continuously

`make local-tick` runs one pass by hand. For ongoing operation, start the background scheduler. The four pipeline stages each tick on their own cadence (poll feeds, trigger watches, drain runs, flush digests), a job every minute deletes the items of deleted feeds (`clean_deleted_feeds`), and daily sweeps delete expired sign-in tokens and stored secrets nothing uses any more (`clean_orphaned_secrets`):

```bash
make up-jobs                  # start the tickers (a pid + log per stage under .jobs/)
tail -f .jobs/drain.log       # watch a stage
make down-jobs                # stop them
```

Each stage is single-flight: a pass that outruns its interval self-skips the next tick, so loops never stack. Production scheduling is then just a plain cron entry per command on the same cadences, with no flock or singleton infrastructure. Override any cadence inline, e.g. `make up-jobs DRAIN_INTERVAL=30`.

The dev loop runs through `make`: [make/README.md](make/README.md) has the important commands, and `make help` the full target list (`make up` / `down`, `make logs`, `make local-test`, `make local-check`, and so on).


### Upgrading a checkout

A quickstart checkout upgrades in place from its directory (an install upgrades with [`magpie-admin upgrade`](README.md#upgrading)):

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


### The CLI from source

The quickstart puts `magpie` on your `PATH`. To work on the CLI by itself, in `apps/cli`:

```bash
uv sync                # creates .venv with deps from uv.lock
uv run magpie --help
uv tool install --editable .   # puts this checkout's magpie on your global PATH
```

### Project structure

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

## Flow

1. **Fork** the repo (external contributors) or create a branch (maintainers).
2. Branch from `main` using the naming convention below.
3. Make your change; keep it focused (one concern per PR).
4. Run the checks locally (`make local-check`, plus `make hooks` once so the
   pre-commit hooks run on every commit).
5. Open a PR against `main`. Its required checks must pass (the list is at
   the top of `.github/workflows/test.yml`); `main` only takes changes
   through a PR.

## Branch naming

Branches are **`<type>/<kebab-slug>`**: a Conventional-Commits type, a slash,
and a short kebab-case description. `main` and release-please's own release-PR
branches (`release-please--…`) are exempt.

```
feat/leaf-only-action-cli     fix/poll-lock-lease     ci/branch-naming
```

| type       | when to use it                                          |
|------------|---------------------------------------------------------|
| `feat`     | a new user-facing capability                            |
| `fix`      | a bug fix                                                |
| `perf`     | a performance improvement (behavior unchanged)          |
| `refactor` | restructure code; no behavior or API change             |
| `docs`     | documentation only                                      |
| `test`     | add or correct tests only                               |
| `ci`       | CI / workflows / pipeline config                        |
| `build`    | build system, dependencies, packaging                   |
| `chore`    | maintenance / tooling that doesn't touch src behavior   |
| `style`    | formatting / whitespace only; no logic change           |
| `revert`   | revert a previous change                                |

The slug is lowercase letters, digits, and `- . _`, starting alphanumeric.
Append `!` to the type to mark a breaking change (e.g. `feat!/drop-legacy-api`),
mirroring the `feat!:` commit marker that bumps the version (see below).

This is enforced in two places by the same script,
[`scripts/check-branch-name.sh`](scripts/check-branch-name.sh):

- **pre-commit**: a commit on a misnamed branch is rejected locally.
- **CI**: the `branch-name` job validates a PR's source branch.

Rename a branch with `git branch -m <new-name>`.

## Commit messages

Use the same Conventional-Commits types for commit subjects, e.g.
`feat(watches): add the activity summary`. Not enforced, but it keeps the
history scannable and matches the branch types.

## Versioning and releases

Releases are cut by [release-please](https://github.com/googleapis/release-please)
from the Conventional-Commit history, on two independent tracks:

- **Product** (the server stack: core, web, email-render) is versioned together
  and tagged `v<x.y.z>`. The services deploy as a unit, so they share one version
  (no per-image compatibility matrix to reason about).
- **The `magpie` CLI** (`apps/cli`, published to PyPI as `openmagpie`) versions on
  its own track, tagged `cli-v<x.y.z>`. It talks to the server over a versioned API
  (`/v1/...`), so CLI/server compatibility is governed by the **API version, not the
  build number**: a CLI works with any server that still serves an API version it
  speaks.

Pre-1.0 SemVer: `feat:` → minor, `fix:` → patch, a breaking change
(`feat!:` / `BREAKING CHANGE:`) → minor (no major bump until 1.0). So the commit
type sets the next version: `feat(cli):` bumps the CLI, `feat(core):` bumps the
product. release-please keeps an open "release PR" per track with the pending
version + changelog; merging that PR cuts the release (tag + GitHub Release). You
don't tag by hand.

Changes exclusive to `web/apps/marketing` or `web/apps/blog` do not trigger new
releases or changelog updates (both deploy on their own), and `docs` commits
never appear in the changelog. A release PR carries a second commit the
automation adds, `chore: lock the release versions`: the bump moves the
manifests and `uv.lock` records their versions, and CI's `uv lock --check`
holds the two together (run `uv lock` after editing a manifest by hand).
Merging the product release PR also tags the images built from that commit
`v<x.y.z>` and `v<x.y>`.

## Running the checks

```bash
make build            # build + start the stack (Django + Postgres + web)
make local-migrate      # migrate, create cache table, bootstrap the OAuth app
make hooks            # install the pre-commit hooks (once)

make local-check        # the full local gate: lint + types + tests
```

`make local-check` mirrors CI: `ruff` (lint + format), `ty` (types),
whitespace + file-length, `makemigrations --check`, and the Django test
suite. See [Development setup](#development-setup) for the dev loop and
`make help` for every target.
