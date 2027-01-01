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

Once setup finishes, keep processing new posts in the background with `make up-jobs` ([Running it continuously](#running-it-continuously)).

<img src="assets/quickstart.gif" alt="The quickstart from a clone to first matches: prerequisites check, LLM setup prompts, personalizing the listener (which subreddits, what to flag, how strict), then the seeded backlog scoring and the ready summary" width="900">

Prefer to not generate seed data? `SKIP_DATA_SEED=1 ./scripts/quickstart/run.sh` brings up the stack without sample data.

It walks you through your first listener (which subreddits to watch, what to flag in plain language, how strict), seeds it, and once an LLM is reachable runs the pipeline once so the first matches print straight to the logs, tagged `[quickstart]`. Matches show up in the terminal, the web app's Activity page (`http://localhost:3001`) and the CLI activity log. Your feed and watch are saved as editable YAML in `config/quickstart/` (see [config/README.md](config/README.md) for editing and reusing them). Want more posts to start with? `DAYS=7 ./scripts/quickstart/seed.sh` backfills a week instead of a day. See [examples/README.md](examples/README.md) for ready-made starters to apply by hand. Or have an AI assistant interview you and build the config: copy the prompt in [Set it up with an AI assistant](examples/README.md#set-it-up-with-an-ai-assistant).


### An LLM endpoint

OpenMagpie is BYO LLM; the dev stack doesn't bundle one. Whatever you already run almost certainly works, because **Ollama, vLLM, llama.cpp, and LM Studio all expose an OpenAI-compatible `/v1` API** (so do hosted providers like OpenAI, Together, or Groq). OpenMagpie talks to that `/v1` endpoint with the standard OpenAI client, so you just point `ENGINE_BASE_URL` at it. The quickstart validates your endpoint and points you at the model of your choice.

- **Local.** Any OpenAI-compatible server on your machine works; point `ENGINE_BASE_URL` at its `/v1`: Ollama (`http://localhost:11434/v1`), vLLM (`:8000/v1`), LM Studio (`:1234/v1`), or llama.cpp (`:8080/v1`). The shipped default is Ollama's `:11434`. New here and want the quickest start? Install [Ollama](https://ollama.com/download), then `ollama pull qwen2.5:7b && ollama serve`.
- **Remote (LAN box, GPU server, cloud).** Set `ENGINE_BASE_URL=http://your-host:11434/v1` in `apps/core/.env`.
- **Hosted API.** Set `ENGINE_BASE_URL=https://api.openai.com/v1` and `ENGINE_API_KEY=...` (local servers leave the key blank).

Set `ENGINE_MODEL` to the model you want to judge with. A 7B model judges in roughly 1 to 3 seconds on Apple Silicon or a recent NVIDIA GPU; CPU-only works but is slower.


### Running it continuously

`make local-tick` runs one pass by hand. For ongoing operation, start the background tickers. Each stage runs on its own cadence (poll feeds, trigger watches, run backfills, drain runs, flush digests, send email), a job every minute deletes the items of deleted feeds (`clean_deleted_feeds`), another checks the LLM and Slack connections whose turn has come, a new one at once and then 15 minutes after each check (`check_due_connections`), and daily sweeps delete expired sign-in tokens and stored secrets nothing uses any more (`clean_orphaned_secrets`); `make/local.mk` lists each with its interval:

```bash
make up-jobs                  # start the tickers (a pid + log per stage under .jobs/)
tail -f .jobs/drain.log       # watch a stage
make down-jobs                # stop them
```

Each stage is single-flight: a pass that outruns its interval self-skips the next tick, so loops never stack. The self-hosted install runs the same commands from its `cron` service ([The services](DEPLOY.md#the-services)). Override any cadence inline, e.g. `make up-jobs DRAIN_INTERVAL=30`.

The dev loop runs through `make`: [make/README.md](make/README.md) has the important commands, and `make help` the full target list (`make up` / `down`, `make logs`, `make local-test`, `make local-check`, and so on).


### Upgrading a checkout

A quickstart checkout upgrades in place from its directory (an install upgrades with [`magpie-admin upgrade`](README.md#upgrading)):

```bash
make upgrade                  # or: ./scripts/upgrade.sh
```

It stops any in-flight job pass, advances the checkout to the latest release tag, rebuilds the stack, applies migrations, and refreshes the `magpie` CLI. If an upgrade stops partway (for example a release that needs a new setting in `apps/core/.env`), run `make upgrade` again: it adds what's missing and finishes the job. If you run the background tickers (`make up-jobs`), run `make down-jobs` first and `make up-jobs` after: a ticker can otherwise start a pass into the old container mid-rebuild, and that pass is killed with it. **Your data is preserved** (the database volume persists, migrations are additive, and it never re-seeds). For the bleeding edge instead of a release, `OPENMAGPIE_BRANCH=main make upgrade`.

A quickstart checkout used as a server (before 0.20.0 that was the only install) moves to the self-hosted install with `magpie-admin import`: see [Moving a git install in](DEPLOY.md#moving-a-git-install-in).


### If your encryption key leaks

Connections and saved webhooks are stored encrypted under `SECRETS_ENCRYPTION_KEY` in `apps/core/.env`, which the quickstart creates. If that file was exposed, change the key:

```bash
make rotate-secrets-key       # makes a new key, re-encrypts what's stored, updates apps/core/.env
```

Core is stopped while it runs; if it's interrupted, run it again to finish (core won't start until you do). On a self-hosted install it's `magpie-admin rotate-key` (see [Changing the encryption key](DEPLOY.md#changing-the-encryption-key)). A new key doesn't undo a leak of your database along with the old key: in that case, also replace the credentials themselves where they were issued.


### The CLI from source

The quickstart puts `magpie` on your `PATH`. To work on the CLI by itself, from the repo root:

```bash
uv sync --all-packages                  # the workspace's one .venv, every member
uv run --no-sync magpie --help
uv tool install --editable apps/cli     # puts this checkout's magpie on your global PATH
```

### Project structure

A uv workspace with one root `uv.lock` for everything Python; `web/` is its own pnpm workspace. [AGENTS.md](AGENTS.md#repo-layout) maps the top level, and each app's `AGENTS.md` maps its own folders: [apps/core](apps/core/AGENTS.md#layout), [apps/cli](apps/cli/AGENTS.md#layout), [web](web/AGENTS.md#layout).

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

make local-check        # the full local gate: lint + types + the CLI check + tests
```

`make local-check` runs most of CI: `ruff` (lint + format) and whitespace,
`ty` (core, the schema package and the CLI), the CLI's tests, and the Django
test suite. The file-length check runs in pre-commit and CI, and
`makemigrations --check` only in CI. See [Development setup](#development-setup) for the dev loop and
`make help` for every target.
